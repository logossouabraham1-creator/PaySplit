PaySplit

PaySplit is a salary distribution platform that allows users to manage wallets, beneficiaries, salary payments, and automated salary allocation rules. It provides allocation previews and internal ledger records for tracking how salary funds are distributed.

Live API: https://paysplit-production.up.railway.app
Interactive API documentation: https://paysplit-production.up.railway.app/docs
Alternative documentation: https://paysplit-production.up.railway.app/redoc
OpenAPI specification: https://paysplit-production.up.railway.app/openapi.json

«Important: PaySplit currently performs internal salary allocation and accounting simulations. It does not connect to banks or payment providers and does not make real transfers to beneficiaries.»

Features

- User registration and login.
- Secure password hashing and JWT authentication.
- Wallet creation and balance retrieval.
- Beneficiary management.
- Configurable salary split rules and priorities.
- Validation that active allocations do not exceed 100%.
- Salary payment recording and tracking.
- Salary allocation previews.
- Simulated salary receipt and internal split execution.
- Internal ledger accounts, journals, and transaction records.
- Application and database health checks.

Technology Stack

- Python
- FastAPI
- MySQL
- PyMySQL
- PyJWT
- Argon2 password hashing
- Pydantic
- Uvicorn
- pytest
- HTTPX

How It Works

1. A user registers and logs in.
2. The user creates a wallet and adds beneficiaries.
3. The user configures salary allocation rules.
4. A salary payment is recorded.
5. PaySplit calculates and previews the allocation.
6. Salary receipt can be simulated.
7. The internal execution process records wallet allocations, beneficiary payable amounts, and accounting entries.
8. The user can retrieve the execution records and ledger totals.

Amounts are stored in kobo (₦1 = 100 kobo) to support accurate currency calculations.

API Endpoints

Authentication

Method| Endpoint| Description
POST| "/auth/register"| Register a user
POST| "/auth/login"| Log in with JSON credentials
POST| "/auth/token"| Obtain an OAuth2 bearer token
GET| "/auth/me"| Retrieve the authenticated user's profile

Wallets

Method| Endpoint| Description
POST| "/wallets/"| Create or retrieve a wallet
GET| "/wallets/me"| Retrieve wallet details
GET| "/wallets/me/balance"| Retrieve wallet balance

Beneficiaries

Method| Endpoint| Description
POST| "/beneficiaries/"| Add a beneficiary
GET| "/beneficiaries/"| List beneficiaries
GET| "/beneficiaries/{beneficiary_id}"| Retrieve a beneficiary
PUT| "/beneficiaries/{beneficiary_id}"| Update a beneficiary
DELETE| "/beneficiaries/{beneficiary_id}"| Delete a beneficiary

Salary Split Rules

Method| Endpoint| Description
POST| "/split-rules/"| Create a split rule
GET| "/split-rules/"| List split rules
GET| "/split-rules/{rule_id}"| Retrieve a split rule
PATCH| "/split-rules/{rule_id}"| Update a split rule
DELETE| "/split-rules/{rule_id}"| Delete a split rule

Salary Payments

Method| Endpoint| Description
POST| "/salary-payments/"| Record a salary payment
GET| "/salary-payments/"| List salary payments
GET| "/salary-payments/{payment_id}"| Retrieve a salary payment
GET| "/salary-payments/{payment_id}/split-preview"| Preview salary allocation
POST| "/salary-payments/{payment_id}/simulate-receipt"| Simulate salary receipt
POST| "/salary-payments/{payment_id}/execute"| Execute internal allocation
GET| "/salary-payments/{payment_id}/execution"| Retrieve execution details

System

Method| Endpoint| Description
GET| "/"| API welcome response
GET| "/health"| Application health check
GET| "/db-health"| Database connection check

Protected endpoints require a valid bearer token. Use the Authorize button in Swagger documentation to authenticate.

Database Structure

The MySQL schema is located at "src/paysplit/sql/schema.sql".

Table| Purpose
"users"| User account information
"auth_tokens"| Authentication token records
"wallets"| User wallet balances
"beneficiaries"| Beneficiary information
"split_rules"| Salary allocation rules
"salary_payments"| Recorded salary payments
"split_executions"| Internal allocation executions
"split_execution_items"| Individual allocation records
"ledger_accounts"| Internal accounting accounts
"journals"| Accounting journal records
"ledger_entries"| Debit and credit entries
"audit_log"| Activity and execution records
"kyc_records"| KYC record structure
"salary_accounts"| Salary account record structure

Foreign keys connect related records, and protected resource queries are scoped to the authenticated user.

Installation and Local Setup

Requirements

- Python 3.13 or newer
- MySQL 8 or newer
- Git

1. Clone the repository

git clone https://github.com/logossouabraham1-creator/PaySplit.git
cd PaySplit

2. Create a virtual environment

python -m venv .venv

Activate it on Linux/macOS:

source .venv/bin/activate

On Windows PowerShell:

.venv\Scripts\Activate.ps1

3. Install dependencies

python -m pip install -r requirements.txt

4. Create the MySQL database

CREATE DATABASE paysplit
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

CREATE USER 'paysplit_user'@'localhost'
IDENTIFIED BY 'your_strong_password';

GRANT ALL PRIVILEGES ON paysplit.*
TO 'paysplit_user'@'localhost';

FLUSH PRIVILEGES;

5. Configure environment variables

Copy ".env.example" to ".env".

Linux/macOS:

cp .env.example .env

Windows PowerShell:

Copy-Item .env.example .env

Update the database credentials and generate a secure JWT secret:

python -c "import secrets; print(secrets.token_urlsafe(48))"

Use the generated value for "JWT_SECRET_KEY".

Never commit your ".env" file or expose production credentials.

6. Run the application

PYTHONPATH=src uvicorn paysplit.main:app --reload

On Windows PowerShell:

$env:PYTHONPATH = "src"
uvicorn paysplit.main:app --reload

Open:

"http://127.0.0.1:8000/docs"

The application initializes its database tables during startup. The MySQL database itself must already exist.

Running Tests

Run the automated tests with:

PYTHONPATH=src pytest -q

The current test suite contains basic application and health-endpoint tests. Full integration coverage for authentication, database operations, salary allocation, and ledger execution remains a future improvement.

Deployment

PaySplit is deployed on Railway.

The repository includes a "Procfile" for running the FastAPI application with Uvicorn.

Configure these environment variables in the hosting platform:

DB_HOST=
DB_PORT=
DB_USER=
DB_PASSWORD=
DB_NAME=
JWT_SECRET_KEY=
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

Use the database connection details supplied by your hosting provider.

Project Structure

PaySplit/
├── .env.example
├── .gitignore
├── Procfile
├── README.md
├── requirements.txt
├── src/
│   └── paysplit/
│       ├── __init__.py
│       ├── auth.py
│       ├── beneficiaries.py
│       ├── config.py
│       ├── database.py
│       ├── main.py
│       ├── salary_payments.py
│       ├── split_rules.py
│       ├── wallets.py
│       └── sql/
│           └── schema.sql
└── tests/
    └── test_main.py

Security and Limitations

- Passwords are stored as hashes.
- Protected endpoints use JWT bearer authentication.
- Database credentials and JWT secrets are loaded from environment variables.
- Database queries use parameterized values.
- Salary distribution and ledger execution are internal simulations.
- Real bank transfers and payment-provider integrations are not currently implemented.

PaySplit is a development and demonstration project, not a production-ready financial service.