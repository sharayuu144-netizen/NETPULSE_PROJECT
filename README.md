# Netpulse

A modular FastAPI device service. Devices are held in memory, with route, service, repository, and event responsibilities kept separate.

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
