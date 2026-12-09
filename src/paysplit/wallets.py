from fastapi import APIRouter, Depends, HTTPException, Response

from paysplit.auth import get_current_user
from paysplit.database import get_db_connection


router = APIRouter(prefix="/wallets", tags=["Wallets"])


@router.post("/")
def create_wallet(
    response: Response,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            # Lock the user record to prevent duplicate wallet creation.
            cursor.execute(
                "SELECT id FROM users WHERE id = %s FOR UPDATE",
                (user["id"],),
            )

            if not cursor.fetchone():
                raise HTTPException(
                    status_code=404,
                    detail="User account not found",
                )

            cursor.execute(
                """
                SELECT id, user_id, currency, balance_kobo, created_at
                FROM wallets
                WHERE user_id = %s
                ORDER BY id
                LIMIT 1
                """,
                (user["id"],),
            )

            wallet = cursor.fetchone()

            if wallet:
                response.status_code = 200
                connection.commit()

                return {
                    "message": "Wallet already exists",
                    "wallet": wallet,
                }

            cursor.execute(
                """
                INSERT INTO wallets (user_id, currency, balance_kobo)
                VALUES (%s, 'NGN', 0)
                """,
                (user["id"],),
            )

            wallet_id = cursor.lastrowid

            cursor.execute(
                """
                SELECT id, user_id, currency, balance_kobo, created_at
                FROM wallets
                WHERE id = %s AND user_id = %s
                """,
                (wallet_id, user["id"]),
            )

            wallet = cursor.fetchone()

        connection.commit()
        response.status_code = 201

        return {
            "message": "Wallet created successfully",
            "wallet": wallet,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/me")
def get_my_wallet(user=Depends(get_current_user)):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, user_id, currency, balance_kobo, created_at
                FROM wallets
                WHERE user_id = %s
                ORDER BY id
                LIMIT 1
                """,
                (user["id"],),
            )

            wallet = cursor.fetchone()

        if not wallet:
            raise HTTPException(
                status_code=404,
                detail="Wallet not found. Create your wallet first.",
            )

        return {
            "message": "Wallet retrieved successfully",
            "wallet": wallet,
        }

    finally:
        connection.close()


@router.get("/me/balance")
def get_my_wallet_balance(user=Depends(get_current_user)):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT currency, balance_kobo
                FROM wallets
                WHERE user_id = %s
                ORDER BY id
                LIMIT 1
                """,
                (user["id"],),
            )

            wallet = cursor.fetchone()

        if not wallet:
            raise HTTPException(
                status_code=404,
                detail="Wallet not found. Create your wallet first.",
            )

        return {
            "currency": wallet["currency"],
            "balance_kobo": wallet["balance_kobo"],
        }

    finally:
        connection.close()