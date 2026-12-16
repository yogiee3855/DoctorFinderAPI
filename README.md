# Doctor Finder API

Backend API that helps travelers quickly find trusted doctors with transparent consultation costs.

> **Note:** This repository is a from-scratch reconstruction of the project, not recovered original source code.

## Current Scope — Milestone 1: Backend Foundation

- Modular FastAPI application structure
- Environment-based configuration (`.env` / environment variables)
- Application logging
- Health-check endpoint with consistent JSON error responses
- Pytest test suite
- No doctor registration, database models, or persistence yet

## Tech Stack

- Python 3.11+ (tested on Python 3.15.3)
- FastAPI
- Uvicorn
- Pydantic / pydantic-settings
- Pytest + HTTPX (tests)

SQLAlchemy and SQLite are part of the target stack and will be introduced with the database milestone.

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
│   │       └── health.py    # GET /health
│   └── core/
│       ├── __init__.py
│       ├── config.py        # Settings loaded from environment / .env
│       └── logging.py       # Logging configuration
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   └── test_health.py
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

Never commit a real `.env` file or credentials. `.env` is ignored by Git; only `.env.example` is tracked.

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
- `GET /docs` — Swagger UI.
- `GET /redoc` — ReDoc UI.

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

The test suite covers the health endpoint, structured error responses (404, 422, 500), and environment-based settings loading and validation.

## Outstanding / Deferred

- Database layer (SQLAlchemy + SQLite), migrations, and doctor/cost models are not implemented yet (future milestone).
- No authentication or authorization yet.
- No rate limiting, request IDs, or metrics yet.
- `starlette.testclient` emits a deprecation warning suggesting `httpx2`; tests still pass with `httpx`.
