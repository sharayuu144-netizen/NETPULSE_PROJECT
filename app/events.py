from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Any, Protocol

import structlog

from app.models import AlertResponse


@dataclass(frozen=True)
class DeviceEvent:
    type: str
    device_id: int
    payload: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class DeviceEventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[DeviceEvent], None]]] = {}

    def subscribe(self, event_type: str, handler: Callable[[DeviceEvent], None]) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: DeviceEvent) -> None:
        for handler in self._handlers.get(event.type, []):
            handler(event)


class AlertRepository(Protocol):
    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        ...


logger = structlog.get_logger("netpulse.event")


def create_offline_alert(repository: AlertRepository, device_id: int) -> None:
    alert = AlertResponse(
        device_id=device_id,
        message=f"Device {device_id} changed status to offline",
        timestamp=datetime.now(UTC),
    )
    repository.save_alert(alert)
    logger.info("offline_alert_created", device_id=device_id)


device_events = DeviceEventBus()
