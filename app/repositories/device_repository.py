from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate


class InMemoryDeviceRepository:
    def __init__(self) -> None:
        self._devices: dict[int, DeviceResponse] = {}
        self._alerts: list[AlertResponse] = []
        self._next_id = 1

    def add_device(self, data: DeviceCreate, device_id: int | None = None) -> DeviceResponse:
        assigned_id = device_id if device_id is not None else self._next_id
        if assigned_id in self._devices:
            raise ValueError(f"Device ID {assigned_id} already exists")

        device = DeviceResponse(device_id=assigned_id, **data.model_dump())
        self._devices[device.device_id] = device.model_copy(deep=True)
        self._next_id = max(self._next_id, assigned_id + 1)
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        return [device.model_copy(deep=True) for device in self._devices.values()]

    def get_device(self, device_id: int) -> DeviceResponse | None:
        device = self._devices.get(device_id)
        return device.model_copy(deep=True) if device is not None else None

    def update_status(self, device_id: int, data: StatusUpdate) -> DeviceResponse | None:
        current = self._devices.get(device_id)
        if current is None:
            return None

        updated = current.model_copy(update=data.model_dump(exclude_unset=True), deep=True)
        self._devices[device_id] = updated
        return updated.model_copy(deep=True)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        stored = alert.model_copy(deep=True)
        self._alerts.append(stored)
        return stored.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        return [alert.model_copy(deep=True) for alert in self._alerts]

    def delete(self, device_id: int) -> DeviceResponse | None:
        device = self._devices.pop(device_id, None)
        return device.model_copy(deep=True) if device is not None else None

    def clear(self) -> None:
        self._devices.clear()
        self._alerts.clear()
        self._next_id = 1
