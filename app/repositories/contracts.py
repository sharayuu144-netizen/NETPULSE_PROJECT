from typing import Protocol

from app.models import AlertResponse, DeviceAnalytics, DeviceCreate, DeviceResponse, StatusUpdate


class DeviceRepository(Protocol):
    def add_device(self, data: DeviceCreate, device_id: int | None = None) -> DeviceResponse:
        ...

    def list_devices(self) -> list[DeviceResponse]:
        ...

    def get_device(self, device_id: int) -> DeviceResponse | None:
        ...

    def update_status(self, device_id: int, data: StatusUpdate) -> DeviceResponse | None:
        ...

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        ...

    def list_alerts(self) -> list[AlertResponse]:
        ...

    def delete(self, device_id: int) -> DeviceResponse | None:
        ...

    def clear(self) -> None:
        ...


class DeviceAnalyticsRepository(Protocol):
    def get_device_analytics(self) -> DeviceAnalytics:
        ...
