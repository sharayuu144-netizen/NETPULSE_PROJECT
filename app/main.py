from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from fastapi.responses import JSONResponse

from app.routes.devices import alerts_router, analytics_router, router as devices_router
from app.routes.auth import router as auth_router
from app.config import CORS_ORIGINS
from app.db.database import Base, engine, get_session
from app.db import models as db_models  # noqa: F401
from app.logging_config import configure_logging
from app.middleware.request_id import request_id_middleware
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Netpulse", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.include_router(auth_router)
app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(analytics_router)
app.middleware("http")(request_id_middleware)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

exception_logger = structlog.get_logger("netpulse.exception")


def _safe_device_id(request: Request) -> int | None:
    raw_id = request.path_params.get("device_id")
    if raw_id is None:
        return None
    try:
        return int(raw_id)
    except (TypeError, ValueError):
        return None


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
    request: Request,
    exc: DeviceAlreadyExistsError,
) -> JSONResponse:
    fields = {"error_type": "device_already_exists"}
    device_id = _safe_device_id(request)
    if device_id is not None:
        fields["device_id"] = device_id
    exception_logger.warning("domain_error", **fields)
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
    request: Request,
    exc: DeviceNotFoundError,
) -> JSONResponse:
    fields = {"error_type": "device_not_found"}
    device_id = _safe_device_id(request)
    if device_id is not None:
        fields["device_id"] = device_id
    exception_logger.warning("domain_error", **fields)
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.get("/health")
def health(session: Session = Depends(get_session, scope="function")) -> dict[str, str]:
    return {"status": "ok"}
