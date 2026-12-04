from __future__ import annotations

import os

import structlog

from app.events import DeviceEvent, create_offline_alert, device_events
from app.models import AlertResponse, DeviceAnalytics, DeviceCreate, DeviceResponse, DeviceSummary, StatusUpdate
from app.repositories.contracts import DeviceAnalyticsRepository, DeviceRepository


logger = structlog.get_logger("netpulse.service")
DEFAULT_PAGE_SIZE = int(os.environ.get("DEFAULT_PAGE_SIZE", "20"))


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceAnalyticsService:
    def __init__(self, repository: DeviceAnalyticsRepository) -> None:
        self._repository = repository

    def get_device_analytics(self) -> DeviceAnalytics:
        return self._repository.get_device_analytics()


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self._repository = repository

    def register(
        self,
        data: DeviceCreate | int,
        device_id: int | DeviceCreate | None = None,
    ) -> DeviceResponse:
        logger.info(
            "device_registration_requested",
            device_id=device_id if isinstance(device_id, int) else None,
        )
        if isinstance(data, int):
            if not isinstance(device_id, DeviceCreate):
                raise TypeError("register(id, data) requires a DeviceCreate payload")
            explicit_id = data
            payload = device_id
        else:
            payload = data
            explicit_id = device_id if isinstance(device_id, int) else None

        if explicit_id is not None and self._repository.get_device(explicit_id) is not None:
            raise DeviceAlreadyExistsError(f"Device ID {explicit_id} already exists")

        try:
            device = self._repository.add_device(payload, device_id=explicit_id)
        except ValueError as exc:
            raise DeviceAlreadyExistsError(str(exc)) from exc

        logger.info("device_registered", device_id=device.device_id)
        device_events.publish(
            DeviceEvent("device.created", device.device_id, device.model_dump())
        )
        return device

    def list(self) -> list[DeviceResponse]:
        return self._repository.list_devices()

    def list_alerts(self) -> list[AlertResponse]:
        return self._repository.list_alerts()

    def get_device_summary(self) -> DeviceSummary:
        devices = self._repository.list_devices()
        counts = {"online": 0, "offline": 0}
        unique_types: set[str] = set()

        for device in devices:
            counts[device.status] += 1
            unique_types.add(device.device_type)

        return DeviceSummary(
            total_devices=len(devices),
            online_count=counts["online"],
            offline_count=counts["offline"],
            device_types=sorted(unique_types),
        )

    def get(self, device_id: int) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Device ID {device_id} not found")
        return device

    def update_status(self, device_id: int, data: StatusUpdate) -> DeviceResponse:
        current = self._repository.get_device(device_id)
        if current is None:
            raise DeviceNotFoundError(f"Device ID {device_id} not found")

        was_online = current.status == "online"
        device = self._repository.update_status(device_id, data)
        if device is None:
            raise DeviceNotFoundError(f"Device ID {device_id} not found")

        logger.info("device_status_changed", device_id=device_id, status=device.status)
        if was_online and device.status == "offline":
            create_offline_alert(self._repository, device_id)

        device_events.publish(
            DeviceEvent("device.updated", device.device_id, device.model_dump())
        )
        return device

    def list_devices(
        self,
        status: str | None = None,
        device_type: str | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        devices = self.list()
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [device for device in devices if device.device_type == device_type]
        if search is not None:
            term = search.casefold()
            devices = [
                device for device in devices
                if term in device.name.casefold() or term in device.ip_address.casefold()
            ]
        devices.sort(key=lambda device: device.device_id)
        if offset is not None and limit is None:
            limit = DEFAULT_PAGE_SIZE
        start = offset or 0
        return devices[start:] if limit is None else devices[start:start + limit]

    def get_device(self, device_id: int) -> DeviceResponse:
        return self.get(device_id)

    def create_device(self, data: DeviceCreate) -> DeviceResponse:
        return self.register(data)

    def update_device(self, device_id: int, data: StatusUpdate) -> DeviceResponse:
        return self.update_status(device_id, data)

    def delete_device(self, device_id: int) -> DeviceResponse | None:
        device = self._repository.delete(device_id)
        if device is not None:
            device_events.publish(
                DeviceEvent("device.deleted", device.device_id, device.model_dump())
            )
        return device
