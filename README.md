# Reto API

FastAPI service for employee sessions, employee registration and attendance records. Endpoint contracts are in [docs/API.v1.md](docs/API.v1.md) and requirements in [docs/REQUIREMENTS.v1.md](docs/REQUIREMENTS.v1.md).

> **Storage is in memory.** Employees, attendance records and revoked tokens are lost when the process stops. The PostgreSQL schema in `../db` is not connected to the API yet.

## Requirements

- Python 3.12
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
| `JWT_SECRET`               | yes      |         | Key used to sign access tokens. The app refuses to start without it. |
| `JWT_TTL_MINUTES`          | no       | `60`    | Access token lifetime.                                             |
| `BOOTSTRAP_ADMIN_EMAIL`    | no       |         | Seeds a first employee, because storage starts empty.              |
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

Edit `.env`: set `JWT_SECRET` and `BOOTSTRAP_ADMIN_PASSWORD`. `.env` is git-ignored. Then start the server:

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

`pytest.ini` already sets the path and the `tests/` directory. The tests do not need environment variables.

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

- **Run a single worker.** Each worker process has its own in-memory state, so `--workers N` with N > 1 gives inconsistent data and token revocation.
- **Data does not survive restarts.** Every restart empties employees and attendance. Only the bootstrap employee is recreated.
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
  application/       use cases (session, employee, attendance)
  infrastructure/    controllers, routes, repositories, tokens, security, clock
tests/               mirrors src/, with fakes in fakes.py
docs/                API and requirements documents
```
