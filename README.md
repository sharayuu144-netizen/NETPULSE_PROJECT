# Netpulse

A modular FastAPI device service using SQLite persistence, with route, service, repository, event, and logging responsibilities kept separate.

## Start

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API documentation.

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
