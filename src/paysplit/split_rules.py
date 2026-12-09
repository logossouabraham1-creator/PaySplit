
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException

from paysplit.auth import get_current_user
from paysplit.database import get_db_connection


router = APIRouter(
    prefix="/split-rules",
    tags=["Salary Split Rules"],
)


class SplitRuleCreate(BaseModel):
    beneficiary_id: int | None = None
    allocation_bps: int = Field(gt=0, le=10000)
    priority: int = Field(default=1, ge=1)


class SplitRuleUpdate(BaseModel):
    beneficiary_id: int | None = None
    allocation_bps: int | None = Field(default=None, gt=0, le=10000)
    priority: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


def check_beneficiary(cursor, beneficiary_id, user_id):
    if beneficiary_id is None:
        return

    cursor.execute(
        """
        SELECT id
        FROM beneficiaries
        WHERE id = %s AND user_id = %s
        """,
        (beneficiary_id, user_id),
    )

    if cursor.fetchone() is None:
        raise HTTPException(
            status_code=404,
            detail="Beneficiary not found",
        )


def lock_user(cursor, user_id):
    cursor.execute(
        "SELECT id FROM users WHERE id = %s FOR UPDATE",
        (user_id,),
    )

    if cursor.fetchone() is None:
        raise HTTPException(status_code=404, detail="User not found")


def check_allocation_limit(
    cursor,
    user_id,
    allocation_bps,
    exclude_rule_id=None,
):
    query = """
        SELECT COALESCE(SUM(allocation_bps), 0) AS total
        FROM split_rules
        WHERE user_id = %s AND is_active = TRUE
    """
    params = [user_id]

    if exclude_rule_id is not None:
        query += " AND id != %s"
        params.append(exclude_rule_id)

    cursor.execute(query, tuple(params))
    result = cursor.fetchone()

    current_total = int(result["total"] or 0)

    if current_total + allocation_bps > 10000:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Active split allocations cannot exceed 100%.",
                "current_allocation_bps": current_total,
                "requested_allocation_bps": allocation_bps,
                "maximum_allocation_bps": 10000,
            },
        )


@router.post("/", status_code=201)
def create_split_rule(
    data: SplitRuleCreate,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            lock_user(cursor, user["id"])

            check_beneficiary(
                cursor,
                data.beneficiary_id,
                user["id"],
            )

            check_allocation_limit(
                cursor,
                user["id"],
                data.allocation_bps,
            )

            cursor.execute(
                """
                INSERT INTO split_rules
                (user_id, beneficiary_id, allocation_bps, priority)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    user["id"],
                    data.beneficiary_id,
                    data.allocation_bps,
                    data.priority,
                ),
            )

            rule_id = cursor.lastrowid

        connection.commit()

        return {
            "message": "Split rule created successfully",
            "rule_id": rule_id,
            "beneficiary_id": data.beneficiary_id,
            "allocation_bps": data.allocation_bps,
            "percentage": data.allocation_bps / 100,
            "priority": data.priority,
            "is_active": True,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/")
def get_split_rules(user=Depends(get_current_user)):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    id,
                    beneficiary_id,
                    allocation_bps,
                    priority,
                    is_active,
                    created_at
                FROM split_rules
                WHERE user_id = %s
                ORDER BY priority ASC, id ASC
                """,
                (user["id"],),
            )

            rules = cursor.fetchall()

        return {
            "count": len(rules),
            "split_rules": rules,
        }

    finally:
        connection.close()


@router.get("/{rule_id}")
def get_split_rule(
    rule_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM split_rules
                WHERE id = %s AND user_id = %s
                """,
                (rule_id, user["id"]),
            )

            rule = cursor.fetchone()

            if rule is None:
                raise HTTPException(
                    status_code=404,
                    detail="Split rule not found",
                )

            return rule

    finally:
        connection.close()


@router.patch("/{rule_id}")
def update_split_rule(
    rule_id: int,
    data: SplitRuleUpdate,
    user=Depends(get_current_user),
):
    updates = data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update information provided",
        )

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            lock_user(cursor, user["id"])

            cursor.execute(
                """
                SELECT *
                FROM split_rules
                WHERE id = %s AND user_id = %s
                """,
                (rule_id, user["id"]),
            )

            existing = cursor.fetchone()

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Split rule not found",
                )

            beneficiary_id = updates.get(
                "beneficiary_id",
                existing["beneficiary_id"],
            )

            check_beneficiary(
                cursor,
                beneficiary_id,
                user["id"],
            )

            allocation_bps = updates.get(
                "allocation_bps",
                existing["allocation_bps"],
            )

            is_active = updates.get(
                "is_active",
                existing["is_active"],
            )

            if is_active:
                check_allocation_limit(
                    cursor,
                    user["id"],
                    allocation_bps,
                    exclude_rule_id=rule_id,
                )

            allowed_fields = {
                "beneficiary_id",
                "allocation_bps",
                "priority",
                "is_active",
            }

            fields = [
                field for field in updates
                if field in allowed_fields
            ]

            assignments = ", ".join(
                f"{field} = %s" for field in fields
            )

            values = [updates[field] for field in fields]

            cursor.execute(
                f"""
                UPDATE split_rules
                SET {assignments}
                WHERE id = %s AND user_id = %s
                """,
                tuple(values + [rule_id, user["id"]]),
            )

        connection.commit()

        return {
            "message": "Split rule updated successfully",
            "rule_id": rule_id,
            "updated_fields": updates,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.delete("/{rule_id}")
def delete_split_rule(
    rule_id: int,
    user=Depends(get_current_user),
):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            lock_user(cursor, user["id"])

            cursor.execute(
                """
                DELETE FROM split_rules
                WHERE id = %s AND user_id = %s
                """,
                (rule_id, user["id"]),
            )

            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Split rule not found",
                )

        connection.commit()

        return {
            "message": "Split rule deleted successfully",
            "rule_id": rule_id,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
