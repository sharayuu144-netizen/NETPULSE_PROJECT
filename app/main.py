from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from sqlalchemy.orm import Session
from fastapi.responses import JSONResponse

from app.routes.devices import alerts_router, router as devices_router
from app.db.database import Base, engine, get_session
from app.db import models as db_models  # noqa: F401
from app.logging_config import configure_logging
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Netpulse", version="1.0.0", lifespan=lifespan)
app.include_router(devices_router)
app.include_router(alerts_router)


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
    request: Request,
    exc: DeviceAlreadyExistsError,
) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
    request: Request,
    exc: DeviceNotFoundError,
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.get("/health")
def health(session: Session = Depends(get_session, scope="function")) -> dict[str, str]:
    return {"status": "ok"}
