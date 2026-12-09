
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from paysplit.auth import get_current_user
from paysplit.database import get_db_connection


router = APIRouter(
    prefix="/beneficiaries",
    tags=["Beneficiaries"],
)


class BeneficiaryRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    bank_name: str | None = Field(default=None, max_length=120)
    account_number: str | None = Field(default=None, max_length=30)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Enter a valid full name")

        return value

    @field_validator("bank_name", "account_number")
    @classmethod
    def clean_optional_fields(cls, value):
        if value is None:
            return None

        value = value.strip()
        return value or None


@router.post("/", status_code=201)
def create_beneficiary(
    data: BeneficiaryRequest,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO beneficiaries
                (user_id, full_name, bank_name, account_number)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    user["id"],
                    data.full_name,
                    data.bank_name,
                    data.account_number,
                ),
            )

            beneficiary_id = cursor.lastrowid

            cursor.execute(
                """
                SELECT id, full_name, bank_name,
                       account_number, created_at
                FROM beneficiaries
                WHERE id = %s AND user_id = %s
                """,
                (beneficiary_id, user["id"]),
            )

            beneficiary = cursor.fetchone()

        connection.commit()

        return {
            "message": "Beneficiary added successfully",
            "beneficiary": beneficiary,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/")
def get_beneficiaries(user=Depends(get_current_user)):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, full_name, bank_name,
                       account_number, created_at
                FROM beneficiaries
                WHERE user_id = %s
                ORDER BY id DESC
                """,
                (user["id"],),
            )

            beneficiaries = cursor.fetchall()

        return {
            "count": len(beneficiaries),
            "beneficiaries": beneficiaries,
        }

    finally:
        connection.close()


@router.get("/{beneficiary_id}")
def get_beneficiary(
    beneficiary_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, full_name, bank_name,
                       account_number, created_at
                FROM beneficiaries
                WHERE id = %s AND user_id = %s
                """,
                (beneficiary_id, user["id"]),
            )

            beneficiary = cursor.fetchone()

        if not beneficiary:
            raise HTTPException(
                status_code=404,
                detail="Beneficiary not found",
            )

        return {
            "beneficiary": beneficiary,
        }

    finally:
        connection.close()


@router.put("/{beneficiary_id}")
def update_beneficiary(
    beneficiary_id: int,
    data: BeneficiaryRequest,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE beneficiaries
                SET full_name = %s,
                    bank_name = %s,
                    account_number = %s
                WHERE id = %s AND user_id = %s
                """,
                (
                    data.full_name,
                    data.bank_name,
                    data.account_number,
                    beneficiary_id,
                    user["id"],
                ),
            )

            if cursor.rowcount == 0:
                cursor.execute(
                    """
                    SELECT id
                    FROM beneficiaries
                    WHERE id = %s AND user_id = %s
                    """,
                    (beneficiary_id, user["id"]),
                )

                if not cursor.fetchone():
                    raise HTTPException(
                        status_code=404,
                        detail="Beneficiary not found",
                    )

            cursor.execute(
                """
                SELECT id, full_name, bank_name,
                       account_number, created_at
                FROM beneficiaries
                WHERE id = %s AND user_id = %s
                """,
                (beneficiary_id, user["id"]),
            )

            beneficiary = cursor.fetchone()

        connection.commit()

        return {
            "message": "Beneficiary updated successfully",
            "beneficiary": beneficiary,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.delete("/{beneficiary_id}")
def delete_beneficiary(
    beneficiary_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                DELETE FROM beneficiaries
                WHERE id = %s AND user_id = %s
                """,
                (beneficiary_id, user["id"]),
            )

            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Beneficiary not found",
                )

        connection.commit()

        return {
            "message": "Beneficiary deleted successfully",
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
