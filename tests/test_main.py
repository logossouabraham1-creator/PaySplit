import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from paysplit.main import app
from paysplit.auth import RegisterRequest
from paysplit.beneficiaries import BeneficiaryRequest
from paysplit.split_rules import SplitRuleCreate
from paysplit.salary_payments import SalaryPaymentCreate


client = TestClient(app)


def test_home():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["application"] == "PaySplit"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_openapi_contains_main_routes():
    paths = app.openapi()["paths"]

    expected = [
        "/auth/register",
        "/auth/login",
        "/auth/me",
        "/wallets/me",
        "/beneficiaries/",
        "/split-rules/",
        "/salary-payments/",
        "/salary-payments/{payment_id}/split-preview",
        "/salary-payments/{payment_id}/execute",
    ]

    for path in expected:
        assert path in paths


def test_protected_wallet_route_requires_authentication():
    response = client.get("/wallets/me")
    assert response.status_code == 401


def test_protected_beneficiary_route_requires_authentication():
    response = client.get("/beneficiaries/")
    assert response.status_code == 401


def test_database_health_returns_503_when_unavailable(monkeypatch):
    from paysplit import main

    monkeypatch.setattr(
        main,
        "check_database_connection",
        lambda: False,
    )

    response = client.get("/db-health")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"


def test_registration_normalizes_email():
    data = RegisterRequest(
        full_name="Test User",
        email="  TEST@example.com ",
        password="StrongPass123",
    )

    assert data.email == "test@example.com"


def test_registration_rejects_invalid_email():
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Test User",
            email="invalid-email",
            password="StrongPass123",
        )


def test_beneficiary_name_is_trimmed():
    data = BeneficiaryRequest(
        full_name="  John Test  "
    )

    assert data.full_name == "John Test"


def test_split_rule_rejects_allocation_above_100_percent():
    with pytest.raises(ValidationError):
        SplitRuleCreate(
            allocation_bps=10001
        )


def test_split_rule_accepts_100_percent():
    data = SplitRuleCreate(
        allocation_bps=10000
    )

    assert data.allocation_bps == 10000


def test_salary_payment_rejects_zero_amount():
    with pytest.raises(ValidationError):
        SalaryPaymentCreate(
            external_reference="PAY-TEST",
            amount_kobo=0,
        )


def test_salary_payment_trims_external_reference():
    data = SalaryPaymentCreate(
        external_reference="  PAY-TEST  ",
        amount_kobo=5000000,
    )

    assert data.external_reference == "PAY-TEST"
