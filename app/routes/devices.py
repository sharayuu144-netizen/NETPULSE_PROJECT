from fastapi import APIRouter, Depends, Query, status

from app.auth import get_current_user, require_admin
from app.db.models import UserRow
from sqlalchemy.orm import Session

from app.models import AlertResponse, DeviceAnalytics, DeviceCreate, DeviceResponse, DeviceStatus, DeviceSummary, DeviceType, StatusUpdate
from app.db.database import get_session
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceAnalyticsService, DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter(prefix="/devices", tags=["devices"])
alerts_router = APIRouter(tags=["alerts"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


def get_device_service(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceService:
    repository = SQLAlchemyDeviceRepository(session)
    return DeviceService(repository)


def get_analytics_service(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceAnalyticsService:
    return DeviceAnalyticsService(SQLAlchemyDeviceRepository(session))


@analytics_router.get("/devices", response_model=DeviceAnalytics)
def get_device_analytics(
    service: DeviceAnalyticsService = Depends(get_analytics_service),
    user: UserRow = Depends(get_current_user),
) -> DeviceAnalytics:
    return service.get_device_analytics()


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(get_current_user),
    status: DeviceStatus | None = None,
    device_type: DeviceType | None = None,
    search: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
) -> list[DeviceResponse]:
    return service.list_devices(
        status=status, device_type=device_type, search=search, limit=limit, offset=offset
    )


@router.get("/summary", response_model=DeviceSummary)
def get_device_summary(
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(get_current_user),
) -> DeviceSummary:
    return service.get_device_summary()


@router.get("/{device_id}/probe")
async def probe_device(
    device_id: int,
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(get_current_user),
) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(
    device_id: int,
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(get_current_user),
) -> DeviceResponse:
    return service.get_device(device_id)


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device already exists"}},
)
def create_device(
    payload: DeviceCreate,
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(require_admin),
) -> DeviceResponse:
    return service.create_device(payload)


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(
    device_id: int,
    payload: StatusUpdate,
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(require_admin),
) -> DeviceResponse:
    return service.update_device(device_id, payload)


@alerts_router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    service: DeviceService = Depends(get_device_service),
    user: UserRow = Depends(get_current_user),
) -> list[AlertResponse]:
    return service.list_alerts()
