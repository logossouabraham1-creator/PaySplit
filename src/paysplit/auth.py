
import os
import re
import hashlib
from datetime import datetime, timedelta, timezone

import jwt
import pymysql

from pwdlib import PasswordHash
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, field_validator

from paysplit import config  # noqa: F401
from paysplit.database import get_db_connection


router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()

# Swagger obtains tokens automatically through this endpoint.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        value = value.strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address")

        return value

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Enter your full name")

        return value

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value):
        if value is None:
            return None

        value = value.strip()
        return value or None


class LoginRequest(BaseModel):
    email: str
    password: str


def get_jwt_settings():
    secret = os.getenv("JWT_SECRET_KEY")

    if not secret or len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must be configured with at least 32 characters"
        )

    algorithm = os.getenv("JWT_ALGORITHM", "HS256")

    if algorithm != "HS256":
        raise RuntimeError("Only HS256 is currently supported")

    expiry = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

    return secret, algorithm, expiry


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(user_id):
    secret, algorithm, expiry = get_jwt_settings()

    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=expiry)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires,
    }

    token = jwt.encode(payload, secret, algorithm=algorithm)

    return token, expires


def issue_token(user_id, connection):
    token, expires = create_access_token(user_id)

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO auth_tokens
            (user_id, token_hash, expires_at)
            VALUES (%s, %s, %s)
            """,
            (
                user_id,
                hash_token(token),
                expires.replace(tzinfo=None),
            ),
        )

    return token


def authenticate_user(email, password, connection):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id, full_name, email, password_hash, status
            FROM users
            WHERE email = %s
            """,
            (email.strip().lower(),),
        )

        user = cursor.fetchone()

    if not user or not password_hash.verify(
        password, user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
        )

    if user["status"] == "suspended":
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended",
        )

    return user


@router.post("/register", status_code=201)
def register(data: RegisterRequest):
    connection = get_db_connection()

    try:
        hashed_password = password_hash.hash(data.password)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users
                (full_name, email, phone, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    data.full_name,
                    data.email,
                    data.phone,
                    hashed_password,
                ),
            )

            user_id = cursor.lastrowid

        token = issue_token(user_id, connection)
        connection.commit()

        return {
            "message": "Registration successful",
            "user": {
                "id": user_id,
                "full_name": data.full_name,
                "email": data.email,
                "status": "pending",
            },
            "access_token": token,
            "token_type": "bearer",
        }

    except pymysql.err.IntegrityError:
        connection.rollback()

        raise HTTPException(
            status_code=409,
            detail="Email or phone number already registered",
        )

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Existing JSON login endpoint remains available.
@router.post("/login")
def login(data: LoginRequest):
    connection = get_db_connection()

    try:
        user = authenticate_user(
            data.email,
            data.password,
            connection,
        )

        token = issue_token(user["id"], connection)
        connection.commit()

        return {
            "message": "Login successful",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "status": user["status"],
            },
            "access_token": token,
            "token_type": "bearer",
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# OAuth2 form login used by Swagger's Authorize button.
@router.post("/token")
def swagger_login(
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    connection = get_db_connection()

    try:
        # Swagger sends the email in the username field.
        user = authenticate_user(
            form_data.username,
            form_data.password,
            connection,
        )

        token = issue_token(user["id"], connection)
        connection.commit()

        return {
            "access_token": token,
            "token_type": "bearer",
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Shared authentication dependency for protected endpoints.
def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        secret, algorithm, _ = get_jwt_settings()

        payload = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
        )

        user_id = int(payload["sub"])

    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT u.id, u.full_name, u.email, u.phone, u.status
                FROM users u
                INNER JOIN auth_tokens t ON t.user_id = u.id
                WHERE t.token_hash = %s
                  AND t.revoked_at IS NULL
                  AND t.expires_at > UTC_TIMESTAMP()
                  AND u.id = %s
                """,
                (hash_token(token), user_id),
            )

            user = cursor.fetchone()

        if not user or user["status"] == "suspended":
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return user

    finally:
        connection.close()


@router.get("/me")
def get_my_account(user=Depends(get_current_user)):
    return {
        "message": "Authentication successful",
        "user": user,
    }
