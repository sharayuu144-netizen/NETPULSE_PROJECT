from fastapi import APIRouter, status

from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceSummary, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter(prefix="/devices", tags=["devices"])
alerts_router = APIRouter(tags=["alerts"])
repository = InMemoryDeviceRepository()
service = DeviceService(repository)


@router.get("", response_model=list[DeviceResponse])
def list_devices() -> list[DeviceResponse]:
    return service.list_devices()


@router.get("/summary", response_model=DeviceSummary)
def get_device_summary() -> DeviceSummary:
    return service.get_device_summary()


@router.get("/{device_id}/probe")
async def probe_device(device_id: int) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(device_id: int) -> DeviceResponse:
    return service.get_device(device_id)


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device already exists"}},
)
def create_device(payload: DeviceCreate) -> DeviceResponse:
    return service.create_device(payload)


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(device_id: int, payload: StatusUpdate) -> DeviceResponse:
    return service.update_device(device_id, payload)


@alerts_router.get("/alerts", response_model=list[AlertResponse])
def list_alerts() -> list[AlertResponse]:
    return repository.list_alerts()
