
from pydantic import BaseModel, Field, field_validator
from fastapi import APIRouter, Depends, HTTPException
from pymysql.err import IntegrityError

from paysplit.auth import get_current_user
from paysplit.database import get_db_connection


router = APIRouter(
    prefix="/salary-payments",
    tags=["Salary Processing"],
)


class SalaryPaymentCreate(BaseModel):
    external_reference: str = Field(min_length=1, max_length=150)
    amount_kobo: int = Field(gt=0)

    @field_validator("external_reference")
    @classmethod
    def validate_reference(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("External reference cannot be empty")

        return value


@router.post("/", status_code=201)
def create_salary_payment(
    data: SalaryPaymentCreate,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:

            # Lock the user record during payment creation.
            cursor.execute(
                "SELECT id FROM users WHERE id = %s FOR UPDATE",
                (user["id"],),
            )

            if cursor.fetchone() is None:
                raise HTTPException(
                    status_code=404,
                    detail="User not found",
                )

            # Check for an existing reference.
            cursor.execute(
                """
                SELECT id
                FROM salary_payments
                WHERE external_reference = %s
                """,
                (data.external_reference,),
            )

            if cursor.fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="This salary payment reference already exists",
                )

            cursor.execute(
                """
                INSERT INTO salary_payments
                (user_id, external_reference, amount_kobo)
                VALUES (%s, %s, %s)
                """,
                (
                    user["id"],
                    data.external_reference,
                    data.amount_kobo,
                ),
            )

            payment_id = cursor.lastrowid

        connection.commit()

        return {
            "message": "Salary payment recorded successfully",
            "payment_id": payment_id,
            "external_reference": data.external_reference,
            "amount_kobo": data.amount_kobo,
            "status": "pending",
        }

    except HTTPException:
        connection.rollback()
        raise

    except IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="This salary payment reference already exists",
        )

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/")
def get_salary_payments(
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    id,
                    external_reference,
                    amount_kobo,
                    status,
                    created_at
                FROM salary_payments
                WHERE user_id = %s
                ORDER BY id DESC
                """,
                (user["id"],),
            )

            payments = cursor.fetchall()

        return {
            "count": len(payments),
            "salary_payments": payments,
        }

    finally:
        connection.close()


@router.get("/{payment_id}")
def get_salary_payment(
    payment_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    id,
                    external_reference,
                    amount_kobo,
                    status,
                    created_at
                FROM salary_payments
                WHERE id = %s AND user_id = %s
                """,
                (payment_id, user["id"]),
            )

            payment = cursor.fetchone()

            if payment is None:
                raise HTTPException(
                    status_code=404,
                    detail="Salary payment not found",
                )

        return payment

    finally:
        connection.close()
