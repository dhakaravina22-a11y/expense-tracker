# Expense Tracker

Personal MVP expense tracker: upload bank statements (CSV / Excel / PDF), consolidate accounts, categorise with rules (no AI), review uncertain rows, track category budgets, and run month/quarter/year reports.

**Roles:** Account Holder (full access) and Household Viewer (read-only).

## Stack

- UI: HTML / CSS / JavaScript
- API: FastAPI
- ORM: SQLAlchemy 2 + Alembic
- DB: SQLite
- Parsing: pandas (CSV/Excel), pdfplumber (PDF)

## Setup

```bash
cd /path/to/expense-tracker
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional migrations (startup also creates tables):

```bash
alembic upgrade head
```

## Run

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open http://127.0.0.1:8000

## Demo flow

1. Sign up as Account Holder.
2. Add a bank account (CSV format).
3. Import `sample_data/sample_statement.csv`.
4. Review unresolved transactions; accept / skip / create rules.
5. Set category budgets; open Dashboard and Reports.

Household Viewer: register with role `HOUSEHOLD_VIEWER` and the holder’s email.

## Tests

```bash
pytest -q
```

## Module branches

Development uses one branch / PR per module into `main`:

`module/scaffold` → `module/auth` → `module/accounts` → `module/import` → `module/categorization` → `module/budgets` → `module/reports-ui`

## Out of MVP

- AI categorisation / insights
- Email / IMAP statement fetch
- Email or WhatsApp notifications
