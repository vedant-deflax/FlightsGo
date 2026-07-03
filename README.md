# Flight Reservation Backend

A production-style backend for a flight reservation system, built with
**FastAPI**, **SQLAlchemy**, **PostgreSQL**, and **JWT authentication**,
following clean architecture principles.

> **Status: Phase 4** — project scaffolding, database connectivity, user
> authentication (register/login), flight CRUD with admin-gated writes
> and public search, bookings (book/cancel/view) with transactional,
> overbooking-safe seat management, and Docker Compose for one-command
> local startup.

## Architecture

The codebase separates concerns into distinct layers so that each piece
can be tested, replaced, or extended independently:

```
app/
├── main.py            # FastAPI app instance, startup hooks, router mounting
├── config.py           # Centralized settings loaded from environment/.env
├── database.py          # SQLAlchemy engine, session factory, Base, get_db
├── models/              # SQLAlchemy ORM models (map to DB tables)
│   ├── user.py
│   ├── flight.py
│   └── booking.py
├── schemas/              # Pydantic schemas (API request/response contracts)
│   ├── user.py
│   ├── flight.py
│   └── booking.py
├── routers/               # Thin HTTP controllers - one file per resource
│   ├── auth.py
│   ├── flights.py
│   └── bookings.py
├── services/               # Business logic, decoupled from FastAPI/HTTP
│   ├── auth_service.py
│   ├── flight_service.py
│   └── booking_service.py
└── utils/                   # Cross-cutting helpers
    ├── security.py           # Password hashing, JWT create/decode
    └── dependencies.py        # get_current_user, get_current_admin_user

scripts/
└── promote_to_admin.py  # CLI to grant admin rights to an existing user

docs/
└── api-requests.http    # Sample requests for every endpoint (REST Client / JetBrains HTTP Client)

Dockerfile
docker-compose.yml       # App + PostgreSQL, for one-command local startup
```

**Request flow:** `router` → `service` → `models` (DB), with `schemas`
validating data in and out at the router boundary. Routers never talk
to the database directly, and services never know about HTTP status
codes — this keeps business logic reusable and easy to unit test.

## Quick Start (Docker — recommended)

The fastest way to get the full stack (API + PostgreSQL) running:

```bash
cp .env.example .env
# Edit .env and set a real SECRET_KEY, e.g.:
#   python -c "import secrets; print(secrets.token_hex(32))"

docker compose up --build
```

That's it. `docker compose` builds the app image, starts PostgreSQL,
waits for it to report healthy, then starts the API. On first startup,
tables are auto-created (see the note on `create_all()` below).

- Swagger UI: http://localhost:8000/docs
- Health check: http://localhost:8000/health
- PostgreSQL is also reachable at `localhost:5432` if you want to inspect
  it directly with `psql` or a GUI client, using the credentials in `.env`.

The `app` service mounts `./app` into the container and runs with
`--reload`, so local code edits are picked up immediately — no rebuild
needed for day-to-day development. Stop everything with `Ctrl+C`, or
`docker compose down` to also remove the containers (add `-v` to also
wipe the database volume).

To promote a user to admin while running via Docker:

```bash
docker compose exec app python scripts/promote_to_admin.py user@example.com
```

## Manual Setup (without Docker)

### 1. Prerequisites

- Python 3.11+
- A running PostgreSQL instance

### 2. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
# then edit .env with your real DATABASE_URL and a strong SECRET_KEY
```

Generate a secure secret key:

```bash
openssl rand -hex 32
```

### 4. Create the database

```bash
createdb flight_reservation_db
```

### 5. Run the server

```bash
uvicorn app.main:app --reload
```

On startup, tables are auto-created via `Base.metadata.create_all()`
for development convenience. **This is a placeholder** — see "Roadmap"
below regarding Alembic migrations.

### 6. Explore the API

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Health check: http://localhost:8000/health

## Sample API Requests

[`docs/api-requests.http`](docs/api-requests.http) contains a runnable
walkthrough of every endpoint — register, login, admin flight CRUD,
public search, booking, cancellation, and the key error cases (403 for
non-admins, 409 for overbooking, 404 for cancelling someone else's
booking, etc.). It works directly with:

- **VS Code**: install the "REST Client" extension (`humao.rest-client`),
  open the file, click "Send Request" above any block.
- **JetBrains IDEs** (PyCharm/IntelliJ): open the file, use the built-in
  HTTP Client the same way.

Each request also has an equivalent `curl` command in a comment
underneath, for anyone without either editor extension installed.

## Authentication Flow

1. **Register**: `POST /api/v1/auth/register`
   ```json
   { "email": "jane@example.com", "full_name": "Jane Doe", "password": "SecurePass123" }
   ```
2. **Login**: `POST /api/v1/auth/login` (form-encoded: `username`, `password`)
   Returns a JWT `access_token`.
3. **Authenticated requests**: send `Authorization: Bearer <access_token>`.
   Test it via `GET /api/v1/auth/me`.

Passwords are hashed with bcrypt (via `passlib`) before storage — plain-text
passwords are never persisted or logged.

## Flight API

| Method | Endpoint                    | Access        | Description                          |
|--------|------------------------------|---------------|---------------------------------------|
| GET    | `/api/v1/flights/`            | Public        | List all flights (paginated)          |
| GET    | `/api/v1/flights/search`      | Public        | Search by `source` and/or `destination` (case-insensitive, partial match) |
| GET    | `/api/v1/flights/{id}`        | Public        | Get a single flight                   |
| POST   | `/api/v1/flights/`            | Admin only    | Add a new flight                      |
| PUT    | `/api/v1/flights/{id}`        | Admin only    | Update a flight (partial updates supported) |
| DELETE | `/api/v1/flights/{id}`        | Admin only    | Delete a flight                       |

**Admin-only enforcement**: write endpoints require a valid JWT belonging
to a user with `is_admin=True`. Regular users get `403 Forbidden`;
unauthenticated requests get `401 Unauthorized`.

**Seat inventory**: `available_seats` is set to `total_seats` when a
flight is created. If an admin updates `total_seats` later (e.g. an
aircraft swap), the number of already-booked seats is preserved and
`available_seats` is recalculated accordingly. Reducing `total_seats`
below the number of seats already booked is rejected with `400 Bad Request`.

### Granting admin access

Registration never accepts an `is_admin` flag — allowing that would let
anyone self-promote. To make a user an admin after they've registered:

```bash
python scripts/promote_to_admin.py user@example.com
```

## Booking API

| Method | Endpoint                          | Access         | Description                    |
|--------|-------------------------------------|----------------|----------------------------------|
| POST   | `/api/v1/bookings/`                  | Authenticated  | Book seats on a flight          |
| POST   | `/api/v1/bookings/{id}/cancel`        | Owner only     | Cancel one of your bookings     |
| GET    | `/api/v1/bookings/me`                 | Authenticated  | View your own bookings (optional `?status=confirmed\|cancelled`) |

A user can only ever see or cancel their own bookings — cancelling
someone else's booking ID returns `404` (not `403`), so a non-owner
can't even confirm that a given booking ID exists.

**Overbooking prevention.** Booking seats is a read-then-write on
`Flight.available_seats` (check there's room, then decrement), which is
a classic race condition under concurrent requests. This is handled
with defense-in-depth, entirely inside `booking_service`:

1. **Row locking** — the flight row is fetched with `SELECT ... FOR
   UPDATE` (`.with_for_update()`), so on PostgreSQL a second concurrent
   booking request for the same flight blocks until the first
   transaction commits, then re-checks availability against fresh data.
2. **A DB-level `CHECK (available_seats >= 0)` constraint** on the
   `flights` table as a backstop, in case the lock is ever bypassed.
3. **One atomic transaction** — the seat decrement and the new booking
   row are written together in a single `db.commit()`, so a crash
   mid-operation can't decrement seats without recording a booking, or
   vice versa.

Cancelling a booking releases its seats back to the flight the same way
(locked, atomic). Booking status is soft-cancelled (`status=cancelled`),
never deleted, preserving history — which is also why cancellation is
`POST /{id}/cancel` rather than `DELETE /{id}`.

**Note on `DATABASE_URL` for local dev without Postgres**: the app also
enables SQLite's foreign-key enforcement automatically (`PRAGMA
foreign_keys=ON`) when `DATABASE_URL` points at SQLite, so behaviors
like "can't delete a flight with existing bookings" work the same in
local dev as they will in production PostgreSQL. `SELECT ... FOR
UPDATE` row locking, however, is a PostgreSQL-only guarantee — SQLite
silently ignores it, so true concurrent-safety testing needs Postgres.

## Roadmap (next phases)

- [ ] Alembic migrations to replace `create_all()`
- [ ] Refresh token endpoint + token revocation/blacklist
- [ ] Automated tests (pytest + httpx) for routers and services
- [ ] Rate limiting and structured logging
- [ ] CI pipeline (lint + test on push)
