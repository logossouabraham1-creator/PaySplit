"""MySQL database connection and schema initialization."""

import os
from pathlib import Path

import pymysql

# Load local .env settings before reading database configuration.
from paysplit import config  # noqa: F401


def get_db_connection():
    required = [
        "DB_HOST",
        "DB_PORT",
        "DB_USER",
        "DB_PASSWORD",
        "DB_NAME",
    ]

    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            f"Missing database configuration: {', '.join(missing)}"
        )

    try:
        port = int(os.environ["DB_PORT"])
    except ValueError as exc:
        raise RuntimeError("DB_PORT must be a valid integer") from exc

    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=port,
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=10,
    )


def check_database_connection():
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() is not None
    finally:
        connection.close()


def initialize_database():
    schema_path = Path(__file__).parent / "sql" / "schema.sql"
    schema = schema_path.read_text(encoding="utf-8")

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            for statement in schema.split(";"):
                statement = statement.strip()

                if statement:
                    cursor.execute(statement)

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
