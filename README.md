# PaySplit

**A salary distribution API built with Python and FastAPI.**

PaySplit allows users to manage salary payments, wallets, beneficiaries, and salary allocation rules. It calculates distributions and records transactions using an internal ledger.

## Live Application

- **API:** https://paysplit-production.up.railway.app
- **Swagger Docs:** https://paysplit-production.up.railway.app/docs
- **ReDoc:** https://paysplit-production.up.railway.app/redoc
- **OpenAPI:** https://paysplit-production.up.railway.app/openapi.json

## Features

- User registration and JWT authentication.
- Secure password hashing with Argon2.
- Wallet and beneficiary management.
- Configurable salary split rules.
- Salary payment recording and allocation previews.
- Simulated salary receipt and allocation execution.
- Internal ledger, transaction records, and audit logs.
- Application and database health checks.

## Technology Stack

- **Language:** Python
- **Framework:** FastAPI
- **Database:** MySQL
- **Database Driver:** PyMySQL
- **Authentication:** JWT
- **Validation:** Pydantic
- **Testing:** Pytest and HTTPX
- **Deployment:** Railway

## API Modules

| Module | Main Endpoints |
|---|---|
| Authentication | `/auth/register`, `/auth/login`, `/auth/me` |
| Wallets | `/wallets/`, `/wallets/me`, `/wallets/me/balance` |
| Beneficiaries | `/beneficiaries/` |
| Split Rules | `/split-rules/` |
| Salary Payments | `/salary-payments/` |
| Allocation Preview | `/salary-payments/{payment_id}/split-preview` |
| Execution | `/salary-payments/{payment_id}/execute` |
| Health | `/health`, `/db-health` |

See the [Swagger documentation](https://paysplit-production.up.railway.app/docs) for all routes, request schemas, and responses.

## Database Design

The MySQL schema is located at `src/paysplit/sql/schema.sql`.

It includes tables for:

- Users and authentication tokens
- Wallets and beneficiaries
- Salary payments and split rules
- Split executions and allocation items
- Ledger accounts, journals, and entries
- KYC records, salary accounts, and audit logs

Financial amounts are stored as integer kobo (₦1 = 100 kobo) to avoid floating-point currency calculations.

## Project Structure

```text
PaySplit/
 src/
   └── paysplit/
       ├── auth.py
       ├── beneficiaries.py
       ├── config.py
       ├── database.py
       ├── main.py
       ├── salary_payments.py
       ├── split_rules.py
       ├── wallets.py
       └── sql/
           └── schema.sql
 tests/
   └── test_main.py
 .env.example
 .gitignore
 Procfile
 requirements.txt
 README.md
```

## Local Setup

Requirements: Python 3.13+ and MySQL 8+.

```bash
git clone https://github.com/logossouabraham1-creator/PaySplit.git
cd PaySplit

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Configure your MySQL credentials and JWT secret using `.env.example`, then start the API:

```bash
PYTHONPATH=src uvicorn paysplit.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to explore the API.

## Testing

Run the automated tests:

```bash
PYTHONPATH=src pytest -q
```

The current test suite covers API routes, health checks, authentication protection, and request validation.

## Deployment

The application is deployed on Railway. Configure the required database and JWT environment variables in the hosting dashboard. Never commit production credentials or `.env` files.

## Important Note

PaySplit currently demonstrates salary distribution through internal simulations and ledger records. It does **not** make real bank transfers or connect to payment providers. Beneficiary payouts remain pending until an external payout integration is added.
