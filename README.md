# Doctor Finder API

Backend API that helps travelers quickly find trusted doctors with transparent consultation costs.

> **Note:** This repository is a from-scratch reconstruction of the project, not recovered original source code.

## Current Scope — Milestone 6: Authentication & User Accounts

Milestones 1–5 remain intact, with the following additions:

- Modular FastAPI application structure
- Environment-based configuration (`.env` / environment variables)
- Application logging
- Health-check endpoint with consistent JSON error responses
- SQLAlchemy 2.x declarative base, engine, and session management
- Alembic-managed SQLite schema initialization and upgrades
- `Doctor` SQLAlchemy model with clinic/contact/profile fields
- `User` SQLAlchemy model with Argon2 password hashing and roles
- Patient-only public registration with controlled doctor/admin provisioning
- Server-side refresh-token rotation/revocation using `jti`
- Login and registration rate limiting with `Retry-After`
- Doctor CRUD endpoints with Pydantic request/response validation:
  - `POST /doctors`
  - `GET /doctors`
  - `GET /doctors/{doctor_id}`
  - `PUT /doctors/{doctor_id}`
  - `DELETE /doctors/{doctor_id}`
- Doctor search, filtering, sorting, and pagination on `GET /doctors`
- Detailed doctor profiles at `GET /doctors/{doctor_id}/profile`
- User registration, login, JWT access/refresh tokens, and role-based access control
- Protected user profile endpoints and admin-only user listing/provisioning
- Pytest test suite using isolated temporary SQLite databases

## Tech Stack

- Python 3.11+ (tested on Python 3.15.3)
- FastAPI
- Uvicorn
- Pydantic / pydantic-settings
- SQLAlchemy 2.x
- Alembic
- SQLite
- Argon2 (`argon2-cffi`)
- JWT (`PyJWT`)
- Pytest + HTTPX (tests)

## Project Structure

```text
DoctorFinderAPI/
├── app/
│   ├── __init__.py
│   ├── main.py              # Application factory, exception handlers, entry point
│   ├── cli.py               # Secure admin/doctor bootstrap CLI
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py  # Current-user, role, and rate-limit dependencies
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── auth.py      # Registration, login, token refresh
│   │       ├── doctors.py   # Doctor CRUD/search/profile endpoints
│   │       ├── health.py    # GET /health
│   │       └── users.py     # User profile and admin user endpoints
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Settings loaded from environment / .env
│   │   ├── logging.py       # Logging configuration
│   │   ├── rate_limit.py    # In-memory auth rate limiter
│   │   └── security.py      # Argon2 hashing and JWT helpers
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
│   │   ├── doctor.py        # Doctor SQLAlchemy model
│   │   ├── refresh_token.py # Tracked refresh-token records
│   │   └── user.py          # User SQLAlchemy model
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_tokens.py   # Atomic token issuance/rotation
│   │   └── users.py         # Controlled user provisioning service
│   └── schemas/
│       ├── __init__.py
│       ├── doctor.py        # Doctor request/response schemas
│       └── user.py          # Auth/user request/response schemas
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_auth.py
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
│       ├── 0001_m5_doctor_profile_columns.py
│       ├── 0002_m6_users.py
│       └── 0003_m6_refresh_tokens.py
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
| `JWT_SECRET_KEY` | generated dev secret | JWT signing secret. Must be explicitly configured, ≥32 bytes, and not a placeholder outside development/testing; required in staging/production. |
| `JWT_ALGORITHM` | `HS256`          | JWT signing algorithm                                     |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime in minutes          |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7`   | Refresh token lifetime in days            |
| `AUTH_RATE_LIMIT_MAX_REQUESTS` | `10` | Per-IP, per-scope login/registration attempts per window |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit window in seconds |

Generate a secure JWT secret instead of using the example placeholder:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

**JWT secret rules:** placeholders (including `replace-with-a-secure-random-secret` from `.env.example`) and secrets shorter than 32 bytes are rejected in every environment. Outside `development`/`testing` (`staging`/`production`), `JWT_SECRET_KEY` must be explicitly provided via the environment or `.env`; application startup fails with an error if the effective JWT configuration is invalid. The generated development default is ephemeral and is not intended for shared or production deployments.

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

The `users` table schema is:

`id`, `email` (unique), `full_name`, `hashed_password` (Argon2id), `role` (`patient`, `doctor`, or `admin`), `created_at`.

The `refresh_tokens` table schema is:

`id`, `jti` (unique), `user_id` (foreign key to `users.id`), `expires_at`, `revoked_at`, `created_at`.

### Database migrations

Run migrations explicitly from the project root:

```powershell
# Apply all migrations (fresh database, or upgrade an existing M4 database in place)
alembic upgrade head

# Show current revision
alembic current

# Roll back the most recent migration (currently refresh_tokens; back up first)
alembic downgrade -1

# Roll back all migrations to the M4 schema
alembic downgrade base

# Re-apply after downgrade
alembic upgrade head
```

macOS/Linux use the same commands. `DATABASE_URL` from the environment or `.env` is used automatically by Alembic. For programmatic use, `app.db.create_alembic_config(database_url)` accepts an explicit URL.

Migration behavior:

- **Fresh database:** `alembic upgrade head` creates the complete M5 `doctors` table, the M6 `users` table, the `refresh_tokens` table, and `alembic_version`.
- **Existing M4 database:** `alembic upgrade head` adds the six nullable profile columns in place without deleting doctor rows, then creates `users` and `refresh_tokens`; existing doctor records receive `NULL` for the new fields.
- **Repeated execution:** `alembic upgrade head` is idempotent.
- **Startup safety:** application startup also runs `alembic upgrade head`; migration failures abort startup rather than silently serving an outdated schema.
- **Downgrade:** removes `refresh_tokens`, then `users`, then the six profile columns while preserving the M4 doctor columns and existing records. Back up data before downgrading because profile values, user accounts, and refresh-token records in dropped columns/tables are lost.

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

#### Authentication and user accounts

| Endpoint | Description |
|----------|-------------|
| `POST /auth/register` | Register a **patient** user (`201 Created`). Requires `email`, `full_name`, `password` (8–128 chars); `role` is optional and only `patient` is accepted. Client-selected `doctor`/`admin` roles are rejected with `422`. Rate limited. |
| `POST /auth/login` | Login with JSON `{"email": "...", "password": "..."}` and receive access and refresh tokens (`200 OK`). Rate limited. |
| `POST /auth/refresh` | Atomically rotate a refresh token: exchange JSON `{"refresh_token": "..."}` for a new tracked access/refresh token pair (`200 OK`). The old refresh token is revoked and returns `401` if reused. |
| `GET /users/me` | Get the authenticated user's profile (`Authorization: Bearer <access_token>`). Also available as `GET /auth/me`. |
| `PUT /users/me`, `PATCH /users/me` | Update the authenticated user's `full_name` and/or `email`. Also available at `/auth/me`. |
| `POST /users` | Provision a `patient`, `doctor`, or `admin` account (admin role required). Controlled provisioning endpoint. |
| `GET /users` | List all users (admin role required). |
| `GET /users/{user_id}` | Get a user by ID (admin role required). |

**JWT and refresh-token behavior**

- Tokens use HS256 with mandatory `exp`, `iat`, `sub`, and `type` (`access` or `refresh`) claims. Refresh tokens also require a unique `jti` tracked in the `refresh_tokens` table.
- Access tokens cannot be used at `/auth/refresh`; refresh tokens cannot access protected endpoints.
- On refresh, the old token is atomically marked revoked (`revoked_at`) and a new refresh token with a new `jti` is issued in the same transaction. Reusing an old, revoked, unknown, or expired refresh token returns `401`. A failed rotation rolls back cleanly.
- Passwords are stored only as Argon2id hashes and never returned by the API. Database transaction errors log only the exception type, not SQL bind values or request credentials.

**Controlled first-admin and privileged-account provisioning**

Public registration can never create doctors or admins. Bootstrap the first admin/doctor from the server shell with the management CLI, which prompts for the password without echo (or accepts `--password-stdin` for automation, avoiding plaintext on the command line):

```powershell
python -m app.cli create-user --email admin@example.com --full-name "Admin User" --role admin
```

The CLI `--role admin` bootstrap is allowed only while no admin account exists; subsequent CLI admin bootstrap attempts are rejected with a clear error. Once an admin exists, create additional doctor/admin accounts through the admin-only `POST /users` endpoint using the admin access token. The CLI can still provision `doctor` and `patient` accounts after an admin exists. The CLI applies migrations and uses `DATABASE_URL` from the environment/`.env`.

**Safe errors and enumeration decisions**

- Validation errors are sanitized globally: only `type`, `loc`, and `msg` are returned; submitted `input` values (including passwords) are never echoed in `422` responses.
- Login returns the same `401 Invalid email or password` error for unknown email and wrong password, with a dummy Argon2 verification for unknown emails to reduce timing differences.
- Registration intentionally returns `409 Email already registered` when an account exists. This is a documented, limited account-enumeration tradeoff for registration usability; login errors remain uniform and registration/login rate limiting mitigates abuse.
- Missing, malformed, expired, or wrong-type tokens return `401` with `WWW-Authenticate: Bearer`; insufficient role returns `403`.

**Authentication rate limiting**

`POST /auth/register` and `POST /auth/login` are rate limited per client IP and endpoint scope (default: `10` attempts per `60` seconds via `AUTH_RATE_LIMIT_MAX_REQUESTS` / `AUTH_RATE_LIMIT_WINDOW_SECONDS`). Exceeding the limit returns `429 Too many requests` with a `Retry-After` header. The built-in limiter is in-memory per process, prunes expired entries, and bounds retained keys; use shared infrastructure/proxy-level limits for multi-worker production deployments.

**Authorization policy for Doctor endpoints**

To preserve M1–M5 backward compatibility, all `/doctors` CRUD, search, and profile endpoints currently remain publicly accessible without authentication. RBAC is enforced on user-account endpoints (`/users/me`, admin-only `POST/GET /users`, `GET /users/{id}`). Restricting Doctor mutations to `doctor`/`admin` roles is intentionally deferred to a future breaking-change milestone.

Example registration and login:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/auth/register -ContentType 'application/json' -Body '{"email":"patient@example.com","full_name":"Patient User","password":"StrongPass123!"}'
Invoke-RestMethod -Method Post -Uri http://localhost:8000/auth/login -ContentType 'application/json' -Body '{"email":"patient@example.com","password":"StrongPass123!"}'
```

Use the returned access token on protected endpoints:

```powershell
Invoke-RestMethod -Uri http://localhost:8000/users/me -Headers @{ Authorization = "Bearer $accessToken" }
```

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

The test suite covers the health endpoint, structured error responses (404, 422, 500) with sanitized validation details, environment-based settings and JWT secret validation, database engine/table/session lifecycle, persistence, database URL security hardening, full Doctor CRUD behavior including validation and transaction rollback, Doctor search/filter/sort/pagination edge cases, Doctor profile retrieval/validation, Alembic migration upgrade/downgrade/fresh-database/existing-M4-record preservation, and authentication/security behavior including Argon2 hashing, patient-only public registration, controlled admin/doctor provisioning (API and CLI), mandatory JWT claims, access/refresh separation and expiry, atomic refresh-token rotation/revocation/reuse rejection, login/registration rate limiting and memory cleanup, safe error/log handling, protected profile endpoints, and role-based access control.

## Outstanding / Deferred

- Future schema changes require new Alembic revisions (`alembic revision --autogenerate -m "..."`); the current chain ends at the M6 refresh-token migration.
- Access tokens are stateless and cannot be revoked before expiry; refresh tokens rotate/revoke server-side, but there is no logout endpoint, token-family reuse detection, or scheduled cleanup of expired refresh-token rows yet.
- Auth rate limiting is in-memory per process; distributed deployments should add a shared limiter or proxy-level limits.
- Registration explicitly returns `409` for existing emails (documented enumeration tradeoff); no email verification or MFA/account lockout yet.
- Doctor CRUD mutations remain public for M1–M5 compatibility; restricting them by role is deferred to a future breaking-change milestone.
- No appointment booking yet.
- Search/filter columns are not indexed yet; add database indexes as data volume grows.
- `starlette.testclient` emits a deprecation warning suggesting `httpx2`; tests still pass with `httpx`.
