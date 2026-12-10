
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



@router.get("/{payment_id}/split-preview")
def preview_salary_split(
    payment_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            # Retrieve the salary payment belonging to this user.
            cursor.execute(
                """
                SELECT id, external_reference, amount_kobo, status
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

            # Only pending payments can use this preview.
            if payment["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail="Split preview is only available for pending salary payments",
                )

            # Retrieve active rules in priority order.
            cursor.execute(
                """
                SELECT
                    id,
                    beneficiary_id,
                    allocation_bps,
                    priority
                FROM split_rules
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY priority ASC, id ASC
                """,
                (user["id"],),
            )

            rules = cursor.fetchall()

        amount_kobo = int(payment["amount_kobo"])
        total_bps = sum(int(rule["allocation_bps"]) for rule in rules)

        if total_bps > 10000:
            raise HTTPException(
                status_code=409,
                detail="Active split rules exceed the 100% allocation limit",
            )

        allocations = []
        total_allocated = 0

        for rule in rules:
            allocation_bps = int(rule["allocation_bps"])

            # Integer arithmetic keeps money calculations precise.
            allocation_amount = (
                amount_kobo * allocation_bps
            ) // 10000

            total_allocated += allocation_amount

            allocations.append({
                "rule_id": rule["id"],
                "beneficiary_id": rule["beneficiary_id"],
                "priority": rule["priority"],
                "allocation_bps": allocation_bps,
                "percentage": allocation_bps / 100,
                "amount_kobo": allocation_amount,
            })

        return {
            "message": "Salary split preview calculated successfully",
            "payment_id": payment["id"],
            "external_reference": payment["external_reference"],
            "payment_status": payment["status"],
            "total_amount_kobo": amount_kobo,
            "total_allocation_bps": total_bps,
            "total_allocated_kobo": total_allocated,
            "unallocated_kobo": amount_kobo - total_allocated,
            "allocations": allocations,
            "execution_status": "preview_only",
            "money_transferred": False,
        }

    finally:
        connection.close()
