# Doctor Finder API

Backend API that helps travelers quickly find trusted doctors with transparent consultation costs.

> **Note:** This repository is a from-scratch reconstruction of the project, not recovered original source code.

## Current Scope — Milestone 3: Doctor CRUD API

Milestones 1 and 2 remain intact, with the following additions:

- Modular FastAPI application structure
- Environment-based configuration (`.env` / environment variables)
- Application logging
- Health-check endpoint with consistent JSON error responses
- SQLAlchemy 2.x declarative base, engine, and session management
- SQLite database initialization through the FastAPI lifespan
- `Doctor` SQLAlchemy model
- Doctor CRUD endpoints with Pydantic request/response validation:
  - `POST /doctors`
  - `GET /doctors`
  - `GET /doctors/{doctor_id}`
  - `PUT /doctors/{doctor_id}`
  - `DELETE /doctors/{doctor_id}`
- Pytest test suite using isolated temporary SQLite databases

## Tech Stack

- Python 3.11+ (tested on Python 3.15.3)
- FastAPI
- Uvicorn
- Pydantic / pydantic-settings
- SQLAlchemy 2.x
- SQLite
- Pytest + HTTPX (tests)

## Project Structure

```text
DoctorFinderAPI/
├── app/
│   ├── __init__.py
│   ├── main.py              # Application factory, exception handlers, entry point
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── doctors.py   # Doctor CRUD endpoints
│   │       └── health.py    # GET /health
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Settings loaded from environment / .env
│   │   └── logging.py       # Logging configuration
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py          # Declarative Base and naming conventions
│   │   ├── engine.py        # Engine and session factory management
│   │   ├── init.py          # Table initialization helper
│   │   ├── session.py       # get_db request-scoped session dependency
│   │   └── url.py           # Database URL validation and masking
│   ├── models/
│   │   ├── __init__.py
│   │   └── doctor.py        # Doctor SQLAlchemy model
│   └── schemas/
│       ├── __init__.py
│       └── doctor.py        # Doctor request/response schemas
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_database.py
│   ├── test_doctors.py
│   ├── test_health.py
│   └── test_security.py
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── requirements-dev.txt
```

## Setup

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

For runtime-only dependencies, install `requirements.txt` instead of `requirements-dev.txt`.

### Environment Variables

Copy the example file and adjust values as needed:

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

| Variable      | Default            | Description                                              |
|---------------|--------------------|----------------------------------------------------------|
| `APP_NAME`    | `Doctor Finder API`| Application title                                         |
| `APP_VERSION` | `0.1.0`            | Application version                                       |
| `ENVIRONMENT` | `development`      | One of `development`, `testing`, `staging`, `production`  |
| `DEBUG`       | `false`            | Enables FastAPI debug mode                                |
| `HOST`        | `0.0.0.0`          | Bind host used when running Uvicorn                       |
| `PORT`        | `8000`             | Bind port used when running Uvicorn                       |
| `LOG_LEVEL`   | `INFO`             | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`        |
| `API_PREFIX`  | `/api/v1`          | Prefix reserved for future versioned API routes           |
| `DATABASE_URL` | `sqlite:///./doctor_finder.db` | SQLAlchemy database connection URL          |
| `DATABASE_ECHO` | `false`          | Log emitted SQL statements when `true`                    |

Never commit a real `.env` file or credentials. `.env` is ignored by Git; only `.env.example` is tracked. Provide database credentials via environment variables, never in source code.

## Database

Database setup is modular and kept separate from API routes:

- `app/db/base.py` defines the SQLAlchemy 2.x declarative `Base`.
- `app/db/engine.py` creates the engine and session factory and disposes the engine.
- `app/db/init.py` creates tables from registered models (`Doctor` is registered via `app/models/__init__.py`).
- `app/db/session.py` provides the `get_db` FastAPI dependency, which yields a `Session` and closes it after the request.
- `app/main.py` creates the engine/session factory, initializes tables during lifespan startup, and disposes connections during shutdown.

The `doctors` table is created automatically on application startup for local SQLite. Its columns are:

`id`, `full_name`, `specialization`, `clinic_name`, `city`, `consultation_fee`, `years_of_experience`, `created_at`.

For tests, each test uses its own temporary SQLite database file via pytest's `tmp_path` fixture.

## Running the API

```powershell
uvicorn app.main:app --reload
```

Or bind using the `HOST` / `PORT` from your environment configuration:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Endpoints

- `GET /health` — returns service status and metadata.
- `POST /doctors` — create a doctor (`201 Created`).
- `GET /doctors` — list all doctors (`200 OK`).
- `GET /doctors/{doctor_id}` — get a doctor by ID (`200 OK`, `404` if missing).
- `PUT /doctors/{doctor_id}` — replace a doctor's details (`200 OK`, `404` if missing).
- `DELETE /doctors/{doctor_id}` — delete a doctor (`204 No Content`, `404` if missing).
- `GET /docs` — Swagger UI.
- `GET /redoc` — ReDoc UI.

#### Doctor payload

`POST /doctors` and `PUT /doctors/{doctor_id}` accept:

```json
{
  "full_name": "Dr. Jane Doe",
  "specialization": "Cardiology",
  "clinic_name": "City Heart Clinic",
  "city": "Lisbon",
  "consultation_fee": "120.50",
  "years_of_experience": 12
}
```

Validation rules:

- String fields are trimmed and must be non-empty within their column limits.
- `consultation_fee` must be a non-negative decimal with at most 10 digits and 2 decimal places.
- `years_of_experience` must be an integer between `0` and `100`.
- Unknown fields are rejected with `422`.

Example doctor response:

```json
{
  "id": 1,
  "full_name": "Dr. Jane Doe",
  "specialization": "Cardiology",
  "clinic_name": "City Heart Clinic",
  "city": "Lisbon",
  "consultation_fee": "120.50",
  "years_of_experience": 12,
  "created_at": "2026-01-01T12:00:00"
}
```

Invalid input returns `422` with the standard error shape. Missing doctors return `404`. Database transaction errors are rolled back and return a generic `500` error without exposing internal details.

Example health response:

```json
{
  "status": "ok",
  "app": "Doctor Finder API",
  "version": "0.1.0",
  "environment": "development"
}
```

Error responses use a consistent shape:

```json
{
  "error": {
    "code": 404,
    "message": "Not Found",
    "path": "/does-not-exist"
  }
}
```

Unhandled errors are logged server-side and return a generic HTTP 500 response without leaking internal details.

## Running Tests

```powershell
python -m pytest -v
```

The test suite covers the health endpoint, structured error responses (404, 422, 500), environment-based settings loading and validation, database engine/table/session lifecycle, persistence, database URL security hardening, and full Doctor CRUD behavior including validation and transaction rollback.

## Outstanding / Deferred

- No database migrations (e.g., Alembic) yet; tables are created via `create_all`.
- No authentication or authorization yet.
- No doctor search/filtering or pagination yet.
- No appointments feature yet.
- No rate limiting, request IDs, or metrics yet.
- `starlette.testclient` emits a deprecation warning suggesting `httpx2`; tests still pass with `httpx`.
