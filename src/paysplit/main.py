
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from paysplit.beneficiaries import router as beneficiaries_router
from paysplit.database import (
    check_database_connection,
    initialize_database,
)
from paysplit.auth import router as auth_router
from paysplit.wallets import router as wallets_router
from paysplit.split_rules import router as split_rules_router
from paysplit.salary_payments import router as salary_payments_router


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="PaySplit API",
    description="Automated salary distribution platform",
    version="1.0.0",
)

app.include_router(auth_router)
app.include_router(wallets_router)
app.include_router(beneficiaries_router)
app.include_router(split_rules_router)
app.include_router(salary_payments_router)


@app.on_event("startup")
def startup():
    try:
        initialize_database()
        logger.info("PaySplit database schema initialized successfully")
    except Exception:
        logger.exception("Database initialization failed")


@app.get("/")
def home():
    return {
        "application": "PaySplit",
        "message": "Welcome to PaySplit API",
        "status": "running",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "application": "PaySplit",
    }


@app.get("/db-health")
def database_health():
    try:
        if check_database_connection():
            return {
                "application": "PaySplit",
                "database": "connected",
                "status": "healthy",
            }

        raise RuntimeError("Database check failed")

    except Exception:
        logger.exception("Database connection check failed")
        return JSONResponse(
            status_code=503,
            content={
                "database": "unavailable",
                "status": "unhealthy",
            },
        )
