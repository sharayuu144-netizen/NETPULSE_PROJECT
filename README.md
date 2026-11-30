# Netpulse

A modular FastAPI device service. Devices are held in memory, with route, service, repository, and event responsibilities kept separate.

## Start

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API documentation.
