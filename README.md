# Doctor Finder API

Backend API that helps travelers quickly find trusted doctors with transparent consultation costs.

> **Note:** This repository is a from-scratch reconstruction of the project, not recovered original source code.

## Current Scope — Milestone 5: Doctor Profiles

Milestones 1–4 remain intact, with the following additions:

- Modular FastAPI application structure
- Environment-based configuration (`.env` / environment variables)
- Application logging
- Health-check endpoint with consistent JSON error responses
- SQLAlchemy 2.x declarative base, engine, and session management
- SQLite database initialization through the FastAPI lifespan
- `Doctor` SQLAlchemy model with clinic/contact/profile fields
- Doctor CRUD endpoints with Pydantic request/response validation:
  - `POST /doctors`
  - `GET /doctors`
  - `GET /doctors/{doctor_id}`
  - `PUT /doctors/{doctor_id}`
  - `DELETE /doctors/{doctor_id}`
- Doctor search, filtering, sorting, and pagination on `GET /doctors`
- Detailed doctor profiles at `GET /doctors/{doctor_id}/profile`
- Pytest test suite using isolated temporary SQLite databases

## Tech Stack

- Python 3.11+ (tested on Python 3.15.3)
- FastAPI
- Uvicorn
- Pydantic / pydantic-settings
- SQLAlchemy 2.x
- Alembic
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
│   │   ├── init.py          # Startup migration runner
│   │   ├── migrations.py    # Programmatic Alembic upgrade/downgrade helpers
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
│   ├── test_migrations.py
│   ├── test_profiles.py
│   ├── test_search.py
│   └── test_security.py
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_m5_doctor_profile_columns.py
├── alembic.ini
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
- `app/db/migrations.py` builds Alembic configuration from the existing models/`DATABASE_URL` and runs upgrades/downgrades.
- `app/db/init.py` runs `alembic upgrade head` during lifespan startup so the app never serves an outdated schema.
- `app/db/session.py` provides the `get_db` FastAPI dependency, which yields a `Session` and closes it after the request.
- `app/main.py` creates the engine/session factory, applies migrations during lifespan startup, and disposes connections during shutdown.

Alembic target metadata comes from `app.db.base.Base` with all models registered via `app/models/__init__.py`. `alembic/env.py` reads `DATABASE_URL` through the existing settings when `sqlalchemy.url` is not explicitly set in `alembic.ini`.

The `doctors` table schema is:

`id`, `full_name`, `specialization`, `clinic_name`, `city`, `consultation_fee`, `years_of_experience`, `clinic_address`, `clinic_phone`, `clinic_email`, `clinic_website`, `biography`, `languages`, `created_at`.

### Database migrations

Run migrations explicitly from the project root:

```powershell
# Apply all migrations (fresh database, or upgrade an existing M4 database in place)
alembic upgrade head

# Show current revision
alembic current

# Roll back the M5 profile-columns migration (drops profile data; back up first)
alembic downgrade -1

# Roll back all migrations to the M4 schema
alembic downgrade base

# Re-apply after downgrade
alembic upgrade head
```

macOS/Linux use the same commands. `DATABASE_URL` from the environment or `.env` is used automatically by Alembic. For programmatic use, `app.db.create_alembic_config(database_url)` accepts an explicit URL.

Migration behavior:

- **Fresh database:** `alembic upgrade head` creates the complete M5 `doctors` table (and `alembic_version`).
- **Existing M4 database:** `alembic upgrade head` adds the six nullable profile columns in place without deleting doctor rows; existing records receive `NULL` for the new fields.
- **Repeated execution:** `alembic upgrade head` is idempotent.
- **Startup safety:** application startup also runs `alembic upgrade head`; migration failures abort startup rather than silently serving an outdated schema.
- **Downgrade:** removes the six profile columns while preserving the M4 columns and existing doctor records. Back up data before downgrading because profile values in those columns are lost.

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
- `GET /doctors` — list, search, filter, sort, and paginate doctors (`200 OK`).
- `GET /doctors/{doctor_id}` — get a doctor by ID (`200 OK`, `404` if missing).
- `GET /doctors/{doctor_id}/profile` — get a doctor's complete profile including clinic and contact details (`200 OK`, `404` if missing).
- `PUT /doctors/{doctor_id}` — update a doctor's details (`200 OK`, `404` if missing).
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
  "years_of_experience": 12,
  "clinic_address": "123 Main Street, Lisbon",
  "clinic_phone": "+351 21 123 4567",
  "clinic_email": "clinic@example.com",
  "clinic_website": "https://example.com/clinic",
  "biography": "Board-certified cardiologist focused on preventive care.",
  "languages": "English, Portuguese"
}
```

The profile fields are optional for backward compatibility. Blank optional values are normalized to `null`. Validation rules:

- String fields are trimmed and must be non-empty within their column limits.
- `consultation_fee` must be a non-negative decimal with at most 10 digits and 2 decimal places.
- `years_of_experience` must be an integer between `0` and `100`.
- `clinic_phone` must contain only common phone characters (`0-9`, `+`, `-`, `(`, `)`, `.`, spaces) and be 5–32 characters.
- `clinic_email` must be a valid email address.
- `clinic_website` must be a valid `http` or `https` URL.
- `clinic_address` is limited to 255 characters, `biography` to 5000, and `languages` to 255.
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
  "clinic_address": "123 Main Street, Lisbon",
  "clinic_phone": "+351 21 123 4567",
  "clinic_email": "clinic@example.com",
  "clinic_website": "https://example.com/clinic",
  "biography": "Board-certified cardiologist focused on preventive care.",
  "languages": "English, Portuguese",
  "created_at": "2026-01-01T12:00:00"
}
```

`GET /doctors/{doctor_id}/profile` returns the same complete profile schema and `404` when the doctor does not exist.

Invalid input returns `422` with the standard error shape. Missing doctors return `404`. Database transaction errors are rolled back and return a generic `500` error without exposing internal details.

#### Search, filtering, sorting, and pagination

`GET /doctors` accepts optional, combinable query parameters:

| Parameter | Description |
|-----------|-------------|
| `name` | Case-insensitive partial match on `full_name`. `search` is accepted as an alias. |
| `specialization` | Case-insensitive exact match on specialization. |
| `city` | Case-insensitive exact match on city. |
| `min_fee` / `max_fee` | Inclusive consultation fee range. `min_consultation_fee` / `max_consultation_fee` are accepted as aliases. |
| `min_experience` | Minimum `years_of_experience` (inclusive). |
| `sort_by` | `name`, `fee`, or `experience`. Defaults to ordering by `id`. |
| `sort_order` | `asc` (default) or `desc`. `order` is accepted as an alias. |
| `limit` | Page size, `1`–`100` (default `100`). |
| `offset` | Number of records to skip, `>= 0` (default `0`). |

All filters combine with `AND`. Results use the same `DoctorResponse` schema as other Doctor endpoints. LIKE wildcards in name searches are escaped, invalid query parameters return `422`, and results are deterministically ordered with `id` as a tie-breaker.

Example:

```text
GET /doctors?name=ali&specialization=Cardiology&city=Lisbon&min_fee=50&max_fee=150&sort_by=fee&order=desc&limit=10&offset=0
```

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

The test suite covers the health endpoint, structured error responses (404, 422, 500), environment-based settings loading and validation, database engine/table/session lifecycle, persistence, database URL security hardening, full Doctor CRUD behavior including validation and transaction rollback, Doctor search/filter/sort/pagination edge cases, Doctor profile retrieval/validation, and Alembic migration upgrade/downgrade/fresh-database/existing-M4-record preservation.

## Outstanding / Deferred

- Future schema changes require new Alembic revisions (`alembic revision --autogenerate -m "..."`); only the initial M5 revision exists.
- No authentication or authorization yet.
- No appointments feature yet.
- Search/filter columns are not indexed yet; add database indexes as data volume grows.
- No rate limiting, request IDs, or metrics yet.
- `starlette.testclient` emits a deprecation warning suggesting `httpx2`; tests still pass with `httpx`.
