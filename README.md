# Reto API

FastAPI service for sessions, employees, attendance and coverage, incidents, courses, reports, the coordinator overview, offline sync, role aliases and privacy/ARCO requests. Endpoint contracts are in [docs/API.v1.md](docs/API.v1.md) and requirements in [docs/REQUIREMENTS.v1.md](docs/REQUIREMENTS.v1.md).

> **Storage.** The API requires the PostgreSQL database from `../db`. Employees, attendance, incidents, capacitations, revoked tokens, login attempts and ARCO requests are stored there. Apply all migrations in `../db/migrations` up to `014` (see `../db/README.md`). Migration `014` adds the report, coordinator and ARCO permissions and the `LoginAttempt` table; without it the API fails on login. There is no in-memory mode.

## Requirements

- Python 3.12
- PostgreSQL 14 or later with the migrations applied (required, there is no in-memory mode)
- `pip` and `venv`

## Setup

Run all commands from the `api/` directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

The app reads environment variables at startup. Locally they come from `.env` (template: `.env.sample`).

| Variable                   | Required | Default | Description                                                        |
|----------------------------|----------|---------|--------------------------------------------------------------------|
| `JWT_SECRET`               | yes      |         | Key used to sign access tokens, at least 32 characters. The app refuses to start without it. |
| `JWT_TTL_MINUTES`          | no       | `60`    | Access token lifetime.                                             |
| `POSTGRES_DB`              | yes      |         | Database name. Same name as in `../db/.env`.                       |
| `POSTGRES_USER`            | yes      |         | Database user. Same as in `../db/.env`.                          |
| `POSTGRES_PASSWORD`        | yes      |         | Database password. Same as in `../db/.env`.                      |
| `POSTGRES_HOST`            | no       | `localhost` | Database host.                                                |
| `POSTGRES_PORT`            | no       | `5432`  | Database port. Same as in `../db/.env`.                            |
| `DB_POOL_MAX_SIZE`         | no       | `10`    | Maximum connections in the pool.                                   |
| `SYNC_MAX_ITEMS`           | no       | `500`   | Maximum items of one `POST /sync`.                                 |
| `LATE_GRACE_MINUTES`       | no       | `10`    | Grace before a self check-in counts as `LATE`.                     |
| `LOGIN_MAX_FAILURES`       | no       | `5`     | Failed logins per email that trigger a lock (429).                 |
| `LOGIN_LOCK_MINUTES`       | no       | `15`    | Window in which failures are counted and the lock lasts.           |
| `BOOTSTRAP_ADMIN_EMAIL`    | no       |         | Creates a first employee if that email does not exist yet.         |
| `BOOTSTRAP_ADMIN_PASSWORD` | if email is set |  | Password of the seeded employee.                                   |
| `BOOTSTRAP_ADMIN_ROLE_ID`  | no       | `1`     | Role of the seeded employee (1 Employee, 2 Coordinator, 3 Manager, 4 Director). |
| `BOOTSTRAP_SUBSIDIARY_ID`  | no       | `1`     | Subsidiary of the seeded employee.                                 |

Generate a secret:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Run locally

```bash
cp .env.sample .env
```

Edit `.env`: set `JWT_SECRET` (32 characters or more) and `BOOTSTRAP_ADMIN_PASSWORD`. Start the database first (see `../db/README.md`) and copy `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_PORT` from `../db/.env`. The bootstrap employee needs `BOOTSTRAP_SUBSIDIARY_ID` and `BOOTSTRAP_ADMIN_ROLE_ID` to exist in the database. Loading `../db/seeds/dev-seed.sql` creates subsidiaries 1 and 2. `.env` is git-ignored. Then start the server:

```bash
uvicorn --factory src.main:create_app --env-file .env --reload --port 8000
```

`--env-file` needs `python-dotenv`, which is in `requirements.txt`.

- Interactive docs: http://localhost:8000/docs
- Smoke test:

```bash
curl -X POST http://localhost:8000/session \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"<BOOTSTRAP_ADMIN_PASSWORD>"}'
```

The response contains the access token. Send it as `Authorization: Bearer <token>` on protected endpoints.

## Tests
```bash
pytest
```
`pytest.ini` already sets the path and the `tests/` directory. Command, access policy and use case tests run without a database, using the fakes in `tests/fakes.py`.
The PostgreSQL adapter and HTTP tests need a real database and are skipped unless `TEST_POSTGRES_DSN` is set. The DSN must belong to a user that can create and drop databases, for example:
```bash
TEST_POSTGRES_DSN=postgresql://estancias_user:<password>@localhost:5432/postgres pytest
```
`tests/conftest.py` creates a temporary database `api_test_<pid>`, applies every file in `../db/migrations`, and drops the database at the end, so existing data is not touched. Some older adapter tests under `tests/infrastructure/repository` and `tests/infrastructure/http` still read `TEST_DATABASE_URL` and are skipped without it.
### Performance tests
Performance tests are marked `perf` and are skipped by default. They run login, `POST /attendance` (20 records), `GET /attendance`, `GET /coverage` and `GET /employee` against a database loaded with `../db/seeds/load-test-seed.sql` (60 or more sites, 30 days of attendance) and expect a p95 under 3 seconds over 10 sequential calls. Load the seed by hand into a scratch database (never production), then run:
```bash
pytest -m perf
```
Check `pytest.ini` and `tests/perf/` for the exact variables the perf tests read.
## Deploy

There is no Dockerfile or CI pipeline in the repository. The steps below deploy on a Linux host.

### 1. Install on the server

```bash
sudo mkdir -p /opt/reto-api && sudo chown "$USER" /opt/reto-api
git clone <repository-url> /tmp/reto && cp -r /tmp/reto/api/. /opt/reto-api/
cd /opt/reto-api
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Store the configuration

Create `/etc/reto-api.env` with mode `600`, using the same keys as `.env.sample`:

```
JWT_SECRET=<generated secret>
JWT_TTL_MINUTES=60
POSTGRES_HOST=<db host>
POSTGRES_PORT=5432
POSTGRES_DB=estancias
POSTGRES_USER=estancias_user
POSTGRES_PASSWORD=<db password>
BOOTSTRAP_ADMIN_EMAIL=admin@example.com
BOOTSTRAP_ADMIN_PASSWORD=<strong password>
```

### 3. Run as a service

`/etc/systemd/system/reto-api.service`:

```ini
[Unit]
Description=Reto API
After=network.target

[Service]
WorkingDirectory=/opt/reto-api
EnvironmentFile=/etc/reto-api.env
ExecStart=/opt/reto-api/.venv/bin/uvicorn --factory src.main:create_app --host 127.0.0.1 --port 8000
Restart=on-failure
User=www-data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now reto-api
sudo systemctl status reto-api
```

### 4. Expose over HTTPS

Put a reverse proxy (nginx, Caddy) in front of `127.0.0.1:8000` and terminate TLS there. The API carries credentials and bearer tokens, so do not serve it over plain HTTP.

### Deployment constraints
- **Run behind HTTPS.** The API carries credentials and bearer tokens. The Android app must not ship with cleartext traffic allowed. See `docs/DATA-PROTECTION.md`.

- **Revoked tokens are stored in PostgreSQL.** Logout survives restarts and is shared by all workers.
- **Rotating `JWT_SECRET` invalidates all issued tokens.**

### Updating

```bash
cd /opt/reto-api
# copy the new version of the code, then:
.venv/bin/pip install -r requirements.txt
sudo systemctl restart reto-api
```

## Project layout

```
src/
  main.py            composition root (create_app)
  domain/            models, ports, policies, errors
  application/       use cases by area (session, employee, attendance, incident, capacitation, report, coordinator, ...)
  infrastructure/    controllers, routes, repositories, tokens, security, clock
tests/               mirrors src/, with fakes in fakes.py
docs/                API, RBAC, data protection and requirements documents
```
