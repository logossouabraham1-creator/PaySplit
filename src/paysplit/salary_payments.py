
import json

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
    def validate_external_reference(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("External reference cannot be empty")
        return value


class SimulateReceiptRequest(BaseModel):
    confirm_simulation: bool


def get_or_create_ledger_account(
    cursor,
    user_id,
    account_code,
    account_name,
    account_type,
):
    cursor.execute(
        """
        INSERT INTO ledger_accounts
            (user_id, account_code, account_name, account_type)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)
        """,
        (user_id, account_code, account_name, account_type),
    )
    return cursor.lastrowid


def add_ledger_entry(
    cursor,
    journal_id,
    ledger_account_id,
    debit=0,
    credit=0,
):
    if debit < 0 or credit < 0:
        raise ValueError("Ledger amounts cannot be negative")

    if debit > 0 and credit > 0:
        raise ValueError("An entry cannot have both debit and credit")

    if debit == 0 and credit == 0:
        raise ValueError("A ledger entry must have an amount")

    cursor.execute(
        """
        INSERT INTO ledger_entries
            (journal_id, ledger_account_id, debit_kobo, credit_kobo)
        VALUES (%s, %s, %s, %s)
        """,
        (journal_id, ledger_account_id, debit, credit),
    )


@router.post("/", status_code=201)
def create_salary_payment(
    data: SalaryPaymentCreate,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM users WHERE id = %s FOR UPDATE",
                (user["id"],),
            )

            if cursor.fetchone() is None:
                raise HTTPException(404, "User not found")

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
                    409,
                    "A salary payment with this external reference already exists",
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
            409,
            "A salary payment with this external reference already exists",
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
                raise HTTPException(404, "Salary payment not found")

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
                raise HTTPException(404, "Salary payment not found")

            cursor.execute(
                """
                SELECT
                    sr.id,
                    sr.beneficiary_id,
                    sr.allocation_bps,
                    sr.priority,
                    b.full_name AS beneficiary_name
                FROM split_rules sr
                LEFT JOIN beneficiaries b
                    ON b.id = sr.beneficiary_id
                   AND b.user_id = sr.user_id
                WHERE sr.user_id = %s
                  AND sr.is_active = TRUE
                ORDER BY sr.priority ASC, sr.id ASC
                """,
                (user["id"],),
            )
            rules = cursor.fetchall()

            total_bps = sum(
                int(rule["allocation_bps"]) for rule in rules
            )

            if total_bps > 10000:
                raise HTTPException(
                    409,
                    "Active split rules exceed the 100% allocation limit",
                )

            amount_kobo = int(payment["amount_kobo"])
            allocations = []
            beneficiary_total = 0
            wallet_rule_total = 0

            for rule in rules:
                allocation = (
                    amount_kobo * int(rule["allocation_bps"])
                ) // 10000

                if rule["beneficiary_id"] is not None:
                    if rule["beneficiary_name"] is None:
                        raise HTTPException(
                            409,
                            "A split rule references an invalid beneficiary",
                        )

                    beneficiary_total += allocation

                else:
                    wallet_rule_total += allocation

                allocations.append({
                    "rule_id": rule["id"],
                    "beneficiary_id": rule["beneficiary_id"],
                    "beneficiary_name": rule["beneficiary_name"],
                    "allocation_bps": int(rule["allocation_bps"]),
                    "amount_kobo": allocation,
                })

            wallet_amount = (
                amount_kobo - beneficiary_total
            )

        return {
            "payment_id": payment_id,
            "external_reference": payment["external_reference"],
            "payment_status": payment["status"],
            "total_amount_kobo": amount_kobo,
            "total_allocation_bps": total_bps,
            "beneficiary_total_kobo": beneficiary_total,
            "wallet_rule_allocation_kobo": wallet_rule_total,
            "wallet_amount_kobo": wallet_amount,
            "unallocated_amount_kobo": max(
                0,
                amount_kobo - beneficiary_total - wallet_rule_total,
            ),
            "allocations": allocations,
            "preview_only": True,
            "money_transferred": False,
        }

    finally:
        connection.close()


@router.post("/{payment_id}/simulate-receipt")
def simulate_salary_receipt(
    payment_id: int,
    data: SimulateReceiptRequest,
    user=Depends(get_current_user),
):
    if data.confirm_simulation is not True:
        raise HTTPException(
            400,
            "You must explicitly confirm this simulation",
        )

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, external_reference, amount_kobo, status
                FROM salary_payments
                WHERE id = %s AND user_id = %s
                FOR UPDATE
                """,
                (payment_id, user["id"]),
            )
            payment = cursor.fetchone()

            if payment is None:
                raise HTTPException(404, "Salary payment not found")

            if payment["status"] != "pending":
                raise HTTPException(
                    409,
                    (
                        "Cannot simulate receipt for a payment "
                        f"with status {payment['status']}"
                    ),
                )

            cursor.execute(
                """
                UPDATE salary_payments
                SET status = 'processing'
                WHERE id = %s AND user_id = %s
                """,
                (payment_id, user["id"]),
            )

            cursor.execute(
                """
                INSERT INTO audit_log
                    (user_id, action, entity_type, entity_id, details)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    user["id"],
                    "salary_receipt_simulated",
                    "salary_payment",
                    payment_id,
                    json.dumps({
                        "external_reference": payment["external_reference"],
                        "amount_kobo": int(payment["amount_kobo"]),
                        "simulation_only": True,
                    }),
                ),
            )

        connection.commit()

        return {
            "message": (
                "Salary receipt simulated successfully. "
                "No real funds were received."
            ),
            "payment_id": payment_id,
            "external_reference": payment["external_reference"],
            "amount_kobo": int(payment["amount_kobo"]),
            "status": "processing",
            "simulation": True,
            "real_money_received": False,
        }

    except HTTPException:
        connection.rollback()
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@router.post("/{payment_id}/execute")
def execute_salary_split(
    payment_id: int,
    user=Depends(get_current_user),
):
    """
    Post an internal accounting allocation.
    Beneficiary items remain pending until a real payout provider is connected.
    """
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM users WHERE id = %s FOR UPDATE",
                (user["id"],),
            )

            if cursor.fetchone() is None:
                raise HTTPException(404, "User not found")

            cursor.execute(
                """
                SELECT id, external_reference, amount_kobo, status
                FROM salary_payments
                WHERE id = %s AND user_id = %s
                FOR UPDATE
                """,
                (payment_id, user["id"]),
            )
            payment = cursor.fetchone()

            if payment is None:
                raise HTTPException(404, "Salary payment not found")

            cursor.execute(
                """
                SELECT id, status
                FROM split_executions
                WHERE salary_payment_id = %s
                """,
                (payment_id,),
            )
            existing_execution = cursor.fetchone()

            if existing_execution:
                raise HTTPException(
                    409,
                    {
                        "message": "This salary payment has already been executed",
                        "execution_id": existing_execution["id"],
                        "execution_status": existing_execution["status"],
                    },
                )

            if payment["status"] != "processing":
                raise HTTPException(
                    409,
                    (
                        "Salary receipt must be confirmed before split "
                        "execution. Use the simulation endpoint for testing."
                    ),
                )

            cursor.execute(
                """
                SELECT
                    sr.id,
                    sr.beneficiary_id,
                    sr.allocation_bps,
                    b.id AS valid_beneficiary_id
                FROM split_rules sr
                LEFT JOIN beneficiaries b
                    ON b.id = sr.beneficiary_id
                   AND b.user_id = sr.user_id
                WHERE sr.user_id = %s
                  AND sr.is_active = TRUE
                ORDER BY sr.priority ASC, sr.id ASC
                """,
                (user["id"],),
            )
            rules = cursor.fetchall()

            total_bps = sum(
                int(rule["allocation_bps"]) for rule in rules
            )

            if total_bps > 10000:
                raise HTTPException(
                    409,
                    "Active split rules exceed the 100% allocation limit",
                )

            beneficiary_totals = {}
            wallet_amount = 0
            amount_kobo = int(payment["amount_kobo"])

            for rule in rules:
                if (
                    rule["beneficiary_id"] is not None
                    and rule["valid_beneficiary_id"] is None
                ):
                    raise HTTPException(
                        409,
                        "A split rule references an invalid beneficiary",
                    )

                allocation = (
                    amount_kobo * int(rule["allocation_bps"])
                ) // 10000

                if rule["beneficiary_id"] is None:
                    wallet_amount += allocation
                else:
                    beneficiary_id = int(rule["beneficiary_id"])
                    beneficiary_totals[beneficiary_id] = (
                        beneficiary_totals.get(beneficiary_id, 0)
                        + allocation
                    )

            beneficiary_total = sum(beneficiary_totals.values())

            # Any unallocated balance and rounding remainder goes to the wallet.
            wallet_amount += amount_kobo - (
                beneficiary_total + wallet_amount
            )

            cursor.execute(
                """
                SELECT id, balance_kobo
                FROM wallets
                WHERE user_id = %s
                ORDER BY id
                LIMIT 1
                FOR UPDATE
                """,
                (user["id"],),
            )
            wallet = cursor.fetchone()

            if wallet is None:
                raise HTTPException(
                    409,
                    "Create a wallet before executing a salary split",
                )

            cursor.execute(
                """
                INSERT INTO split_executions
                    (salary_payment_id, total_amount_kobo, status, executed_at)
                VALUES (%s, %s, 'completed', UTC_TIMESTAMP())
                """,
                (payment_id, amount_kobo),
            )
            execution_id = cursor.lastrowid

            for beneficiary_id, payout_amount in beneficiary_totals.items():
                if payout_amount <= 0:
                    continue

                cursor.execute(
                    """
                    INSERT INTO split_execution_items
                        (execution_id, beneficiary_id, wallet_id,
                         amount_kobo, status)
                    VALUES (%s, %s, NULL, %s, 'pending')
                    """,
                    (execution_id, beneficiary_id, payout_amount),
                )

            if wallet_amount > 0:
                cursor.execute(
                    """
                    UPDATE wallets
                    SET balance_kobo = balance_kobo + %s
                    WHERE id = %s AND user_id = %s
                    """,
                    (wallet_amount, wallet["id"], user["id"]),
                )

                cursor.execute(
                    """
                    INSERT INTO split_execution_items
                        (execution_id, beneficiary_id, wallet_id,
                         amount_kobo, status)
                    VALUES (%s, NULL, %s, %s, 'completed')
                    """,
                    (execution_id, wallet["id"], wallet_amount),
                )

            if wallet_amount + beneficiary_total != amount_kobo:
                raise ValueError("Split allocations do not balance")

            clearing_account_id = get_or_create_ledger_account(
                cursor,
                None,
                "PAYMENTS_CLEARING_NGN",
                "Salary Funds Clearing - NGN",
                "asset",
            )

            wallet_account_id = get_or_create_ledger_account(
                cursor,
                user["id"],
                f"U{user['id']}_WALLET_NGN",
                f"User {user['id']} Wallet Liability - NGN",
                "liability",
            )

            cursor.execute(
                """
                INSERT INTO journals (reference, description, status)
                VALUES (%s, %s, 'posted')
                """,
                (
                    f"SALARY-SPLIT-{payment_id}",
                    (
                        "Internal salary allocation for "
                        f"{payment['external_reference']}"
                    ),
                ),
            )
            journal_id = cursor.lastrowid

            add_ledger_entry(
                cursor,
                journal_id,
                clearing_account_id,
                debit=amount_kobo,
            )

            if wallet_amount > 0:
                add_ledger_entry(
                    cursor,
                    journal_id,
                    wallet_account_id,
                    credit=wallet_amount,
                )

            for beneficiary_id, payout_amount in beneficiary_totals.items():
                if payout_amount <= 0:
                    continue

                payable_account_id = get_or_create_ledger_account(
                    cursor,
                    user["id"],
                    f"U{user['id']}_B{beneficiary_id}_PAYABLE",
                    f"User {user['id']} Beneficiary {beneficiary_id} Payable",
                    "liability",
                )

                add_ledger_entry(
                    cursor,
                    journal_id,
                    payable_account_id,
                    credit=payout_amount,
                )

            cursor.execute(
                """
                SELECT
                    COALESCE(SUM(debit_kobo), 0) AS total_debits,
                    COALESCE(SUM(credit_kobo), 0) AS total_credits
                FROM ledger_entries
                WHERE journal_id = %s
                """,
                (journal_id,),
            )
            totals = cursor.fetchone()

            if int(totals["total_debits"]) != int(totals["total_credits"]):
                raise ValueError("Ledger journal is not balanced")

            cursor.execute(
                """
                INSERT INTO audit_log
                    (user_id, action, entity_type, entity_id, details)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    user["id"],
                    "salary_split_executed",
                    "split_execution",
                    execution_id,
                    json.dumps({
                        "external_reference": payment["external_reference"],
                        "amount_kobo": amount_kobo,
                        "wallet_amount_kobo": wallet_amount,
                        "beneficiary_total_kobo": beneficiary_total,
                        "journal_id": journal_id,
                        "total_debits_kobo": int(totals["total_debits"]),
                        "total_credits_kobo": int(totals["total_credits"]),
                        "simulation_only": True,
                        "real_bank_transfer": False,
                    }),
                ),
            )

            cursor.execute(
                """
                UPDATE salary_payments
                SET status = 'completed'
                WHERE id = %s AND user_id = %s
                """,
                (payment_id, user["id"]),
            )

        connection.commit()

        return {
            "message": "Salary split executed successfully. No real bank transfer was made.",
            "payment_id": payment_id,
            "execution_id": execution_id,
            "journal_id": journal_id,
            "amount_kobo": amount_kobo,
            "wallet_amount_kobo": wallet_amount,
            "beneficiary_total_kobo": beneficiary_total,
            "status": "completed",
            "real_bank_transfer": False,
        }

    except HTTPException:
        connection.rollback()
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@router.get("/{payment_id}/execution")
def get_salary_split_execution(
    payment_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    se.id,
                    se.salary_payment_id,
                    se.total_amount_kobo,
                    se.status,
                    se.executed_at
                FROM split_executions se
                JOIN salary_payments sp
                    ON sp.id = se.salary_payment_id
                WHERE se.salary_payment_id = %s
                  AND sp.user_id = %s
                """,
                (payment_id, user["id"]),
            )
            execution = cursor.fetchone()

            if execution is None:
                raise HTTPException(404, "Split execution not found")

            cursor.execute(
                """
                SELECT
                    id,
                    beneficiary_id,
                    wallet_id,
                    amount_kobo,
                    status
                FROM split_execution_items
                WHERE execution_id = %s
                ORDER BY id
                """,
                (execution["id"],),
            )
            items = cursor.fetchall()

            cursor.execute(
                """
                SELECT
                    j.id AS journal_id,
                    j.reference,
                    j.status AS journal_status,
                    COALESCE(SUM(le.debit_kobo), 0) AS total_debits,
                    COALESCE(SUM(le.credit_kobo), 0) AS total_credits
                FROM journals j
                LEFT JOIN ledger_entries le
                    ON le.journal_id = j.id
                WHERE j.reference = %s
                GROUP BY j.id, j.reference, j.status
                """,
                (f"SALARY-SPLIT-{payment_id}",),
            )
            journal = cursor.fetchone()

        return {
            "execution": execution,
            "items": items,
            "journal": journal,
        }

    finally:
        connection.close()
