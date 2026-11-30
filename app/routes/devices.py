from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceSummary, StatusUpdate
from app.db.database import get_session
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter(prefix="/devices", tags=["devices"])
alerts_router = APIRouter(tags=["alerts"])


def get_device_service(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceService:
    repository = SQLAlchemyDeviceRepository(session)
    return DeviceService(repository)


@router.get("", response_model=list[DeviceResponse])
def list_devices(service: DeviceService = Depends(get_device_service)) -> list[DeviceResponse]:
    return service.list_devices()


@router.get("/summary", response_model=DeviceSummary)
def get_device_summary(service: DeviceService = Depends(get_device_service)) -> DeviceSummary:
    return service.get_device_summary()


@router.get("/{device_id}/probe")
async def probe_device(
    device_id: int,
    service: DeviceService = Depends(get_device_service),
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
) -> DeviceResponse:
    return service.update_device(device_id, payload)


@alerts_router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(service: DeviceService = Depends(get_device_service)) -> list[AlertResponse]:
    return service.list_alerts()
