# Netpulse

A modular FastAPI device service using SQLite persistence, with route, service, repository, event, and logging responsibilities kept separate.

## Start

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API documentation.

## Device Registration

`POST /devices` requires `name` (1 to 100 characters, not whitespace-only),
`device_type` (`router`, `switch`, or `server`), and an IPv4 `ip_address`.
`status` is optional and defaults to `online`; it can also be `offline`.
Successful requests return 201 with the assigned `device_id` and device fields;
invalid requests return 422 with validation details. Device IDs are unique, but
the API permits repeated names and IP addresses; the seed script separately
skips existing names or IP addresses.

Direct browser requests are allowed from the default Vite development origins
`http://localhost:5173` and `http://127.0.0.1:5173`. `X-Request-ID` can be
sent and read by the browser. Other origins require a proxy or CORS configuration.

## Device Listing

`GET /devices` returns a JSON list sorted by `device_id`. Optional `status` and
`device_type` filters use the values accepted by device creation. `search` matches
name or IP address by case-insensitive substring; filters can be combined.

`limit` accepts 1 through 100 and `offset` accepts nonnegative integers. Omitting
both returns all matches. Supplying `offset` without `limit` uses
`DEFAULT_PAGE_SIZE`, configured through the environment (default: 20). Explicit
`offset=0` also uses this default when `limit` is omitted.

## Device Analytics

`GET /analytics/devices` returns device totals, counts grouped by device type
and status, total alerts, alert counts for every device, devices with at least
two alerts, and the latest alert for each device with an alert. Groups are
ordered by type and status, device counts by ID, repeated devices by descending
alert count then ID, and latest alerts by descending timestamp then alert ID.
When timestamps match, the alert with the greater ID is considered latest.

The alert table has no foreign-key constraint, so `total_alerts` includes orphan
alerts, while per-device counts and latest alerts include only existing devices.
Devices without alerts have a count of zero. Empty databases return zero totals
and empty lists. The endpoint only reads data and preserves `X-Request-ID`.

## Demo Alerts

After backing up `netpulse.db`, run `python scripts/seed_demo_alerts.py` to add
four clearly marked Hands-on 7 demo alerts for existing devices. Re-running the
command does not duplicate them. To remove only these demo alerts, run
`python scripts/seed_demo_alerts.py --cleanup`; cleanup matches the dedicated
`DEMO ALERT [NETPULSE HANDS-ON 7]:` message prefix and leaves other alerts and
all device rows unchanged.

## Seed Devices

From the project root, with the application dependencies installed, run:

```bash
python scripts/seed_devices.py
```

This inserts the supplied 15 demo devices into the application's existing
`netpulse.db` using its configured session and creation service. IDs are assigned
by the existing repository, and the supplied statuses are accepted on creation.
An existing exact name or IP address causes that row to be skipped, without
changing the existing device. All inserts commit in one transaction. The script
reports inserted/skipped counts; on an empty database, the first run reports
`Inserted: 15; skipped: 0` and subsequent runs report `Inserted: 0; skipped: 15`.
Run one seed process at a time; names and IP addresses have no database uniqueness
constraints. Existing tables and records are never reset or deleted.

## ASGI and SQLAlchemy

Uvicorn is the ASGI server and `app.main:app` is the FastAPI ASGI application. ASGI supports async endpoints, including the simulated device probe.

For this small lab, synchronous SQLAlchemy database lookups execute in normal route code. Database-backed routes should prefer `def` rather than `async def` so FastAPI runs them outside the async event loop. The probe route also verifies the existing device through synchronous SQLAlchemy, while the 0.2-second simulated delay remains async; this lab deliberately keeps that small trade-off explicit.

The older synchronous WSGI interface executes Python web handlers through a different server/application contract. It does not expose native async ASGI concurrency, while ASGI can manage concurrent async operations such as simulated probes.

## Structured logging

Run the application with:

```bash
./.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Application events are emitted as one JSON object per line. Common fields include:

- `event`: stable event name, such as `device_registered`, `device_status_changed`, `offline_alert_created`, `domain_error`, `request_completed`, or `unhandled_exception`.
- `level`: `info`, `warning`, or `error`.
- `timestamp`: ISO timestamp in UTC.
- `request_id`: request correlation ID from a valid `X-Request-ID` header or a generated UUID hex value.
- `device_id`: the safe numeric device identifier associated with a device event or 404.

`request_id` identifies one HTTP request. `device_id` identifies a NetPulse device. They are different values and should not be substituted for each other.

Use `INFO` for successful workflow and request completion events, `WARNING` for handled domain errors, and `ERROR` for unexpected exceptions. Never log whole request bodies, passwords, tokens, authorization values, personal data, or secret-bearing connection URLs.

Sensitive processor fields named `password`, `token`, `api_key`, `authorization`, and `secret` are redacted as `***`, case-insensitively. Redaction is a last-resort safety net; developers must still avoid sensitive structures and whole-body logging.

## Authentication and demo accounts

Copy `.env.example` to `.env`, set `JWT_SECRET_KEY`, `DEMO_ADMIN_PASSWORD`, and `DEMO_VIEWER_PASSWORD`, and keep `.env` uncommitted. The JWT signing secret is generated locally if absent. Passwords must be at least 12 characters and are stored only as Argon2 hashes.

```bash
python -m scripts.seed_users
python -m scripts.seed_users
python -m pytest -q
cd frontend
npm run build
npm run dev
```

The first seed inserts missing `admin` and `viewer` users. The second seed skips both existing usernames without changing passwords or hashes. Start the API with port 8001 and the React app with port 5173:

```bash
./.venv/bin/python -m uvicorn app.main:app --reload --port 8001
cd frontend && npm run dev
```

Live routes: `POST /auth/login`, `GET /auth/me`, public `GET /health`, protected data routes, admin-only `POST /devices`, and admin-only `PATCH /devices/{device_id}/status`. React stores the JWT and profile only in memory. A browser refresh therefore requires login again.

See `SECURITY_ASSESSMENT.md` for the current control assessment and residual limitations.
