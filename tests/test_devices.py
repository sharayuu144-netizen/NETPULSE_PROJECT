from datetime import datetime, UTC

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.models import AlertResponse, DeviceCreate, StatusUpdate
from app.repositories import InMemoryDeviceRepository
from app.routes.devices import repository, service
from app.services import device_service
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

client = TestClient(app)


def setup_function() -> None:
    repository.clear()


def test_requested_route_inventory() -> None:
    openapi = app.openapi()
    paths = openapi["paths"]

    assert set(paths["/devices"]) >= {"get", "post"}
    assert "get" in paths["/devices/summary"]
    assert "get" in paths["/devices/{device_id}/probe"]
    assert "get" in paths["/devices/{device_id}"]
    assert "patch" in paths["/devices/{device_id}/status"]
    assert "get" in paths["/alerts"]
    assert "get" in paths["/health"]

    schemas = openapi["components"]["schemas"]
    assert schemas["DeviceCreate"]["examples"]
    assert schemas["StatusUpdate"]["examples"]
    assert "404" in paths["/devices/{device_id}"]["get"]["responses"]
    assert "409" in paths["/devices"]["post"]["responses"]
    assert "404" in paths["/devices/{device_id}/status"]["patch"]["responses"]


def test_alerts_route() -> None:
    response = client.get("/alerts")

    assert response.status_code == 200
    assert response.json() == []


def test_domain_exception_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "name": "Duplicate Device",
        "device_type": "server",
        "ip_address": "10.7.0.1",
        "status": "online",
    }

    def raise_duplicate(data: DeviceCreate) -> object:
        raise DeviceAlreadyExistsError("Device ID 1 already exists")

    monkeypatch.setattr(service, "create_device", raise_duplicate)
    duplicate = client.post("/devices", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Device ID 1 already exists"}

    monkeypatch.setattr(service, "get_device", lambda device_id: (_ for _ in ()).throw(DeviceNotFoundError("Device ID 99999 not found")))
    missing = client.get("/devices/99999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Device ID 99999 not found"}


def test_request_validation_returns_422() -> None:
    invalid = client.post(
        "/devices",
        json={"name": "Invalid", "device_type": "router", "ip_address": "not-an-ip"},
    )

    assert invalid.status_code == 422


def test_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_device_crud() -> None:
    created = client.post(
        "/devices",
        json={"name": "Core Router", "device_type": "router", "ip_address": "192.168.1.1", "status": "online"},
    )

    assert created.status_code == 201
    device = created.json()
    assert device["device_id"] == 1

    listed = client.get("/devices")
    assert listed.status_code == 200
    assert listed.json() == [device]

    updated = client.patch(
        f"/devices/{device['device_id']}/status",
        json={"status": "offline"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"

    missing = client.get(f"/devices/{device['device_id'] + 100}")
    assert missing.status_code == 404


def test_device_create_defaults_to_online() -> None:
    device = DeviceCreate(name="API Server", device_type="server", ip_address="10.0.0.2")

    assert device.status == "online"


@pytest.mark.parametrize("ip_address", ["10.0.0.999", "2001:db8::1", "not-an-ip"])
def test_device_create_rejects_non_ipv4_addresses(ip_address: str) -> None:
    with pytest.raises(ValidationError):
        DeviceCreate(name="Test Device", device_type="switch", ip_address=ip_address)


def test_alert_response_fields() -> None:
    timestamp = datetime.now(UTC)
    alert = AlertResponse(device_id=1, message="Device is offline", timestamp=timestamp)

    assert alert.device_id == 1
    assert alert.message == "Device is offline"
    assert alert.timestamp == timestamp


def test_repository_returns_copies_and_keeps_alerts_in_memory() -> None:
    in_memory = InMemoryDeviceRepository()
    device = in_memory.add_device(
        DeviceCreate(name="Branch Switch", device_type="switch", ip_address="10.1.1.8")
    )

    device.name = "Mutated Caller"
    stored = in_memory.get_device(device.device_id)
    assert stored is not None
    assert stored.name == "Branch Switch"

    updated = in_memory.update_status(device.device_id, StatusUpdate(status="offline"))
    assert updated is not None
    assert updated.status == "offline"

    alert = AlertResponse(
        device_id=device.device_id,
        message="Device changed status",
        timestamp=datetime.now(UTC),
    )
    in_memory.save_alert(alert)

    alerts = in_memory.list_alerts()
    alerts[0].message = "Mutated Alert"

    assert in_memory.list_alerts()[0].message == "Device changed status"


def test_service_register_duplicate_and_missing_errors() -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    payload = DeviceCreate(name="Edge Router", device_type="router", ip_address="10.2.0.1")

    service.register(7, payload)

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(7, payload)

    with pytest.raises(DeviceNotFoundError):
        service.get(999)

    with pytest.raises(DeviceNotFoundError):
        service.update_status(999, StatusUpdate(status="offline"))


def test_service_only_triggers_offline_alert_on_online_to_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    calls: list[int] = []
    monkeypatch.setattr(device_service, "create_offline_alert", lambda repo, device_id: calls.append(device_id))

    offline_initial = DeviceCreate(
        name="Offline Server",
        device_type="server",
        ip_address="10.3.0.1",
        status="offline",
    )
    initial = service.register(1, offline_initial)
    service.update_status(initial.device_id, StatusUpdate(status="offline"))
    assert calls == []

    online_initial = DeviceCreate(
        name="Online Switch",
        device_type="switch",
        ip_address="10.3.0.2",
        status="online",
    )
    online = service.register(2, online_initial)
    service.update_status(online.device_id, StatusUpdate(status="offline"))
    service.update_status(online.device_id, StatusUpdate(status="offline"))

    assert calls == [2]


def test_http_offline_transition_creates_one_alert() -> None:
    initial_offline = client.post(
        "/devices",
        json={"name": "Initial Offline", "device_type": "server", "ip_address": "10.4.0.1", "status": "offline"},
    )
    assert initial_offline.status_code == 201

    first_offline = initial_offline.json()["device_id"]
    client.patch(f"/devices/{first_offline}/status", json={"status": "offline"})
    assert client.get("/alerts").json() == []

    online = client.post(
        "/devices",
        json={"name": "Online Device", "device_type": "router", "ip_address": "10.4.0.2", "status": "online"},
    )
    assert online.status_code == 201
    device_id = online.json()["device_id"]

    first_transition = client.patch(f"/devices/{device_id}/status", json={"status": "offline"})
    repeated_transition = client.patch(f"/devices/{device_id}/status", json={"status": "offline"})
    assert first_transition.status_code == 200
    assert repeated_transition.status_code == 200

    alerts = client.get("/alerts")
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    assert alerts.json()[0]["device_id"] == device_id
    assert alerts.json()[0]["message"] == f"Device {device_id} changed status to offline"


def test_device_summary_counts_and_unique_sorted_types() -> None:
    client.post(
        "/devices",
        json={"name": "Router One", "device_type": "router", "ip_address": "10.6.0.1", "status": "online"},
    )
    client.post(
        "/devices",
        json={"name": "Server One", "device_type": "server", "ip_address": "10.6.0.2", "status": "offline"},
    )
    client.post(
        "/devices",
        json={"name": "Router Two", "device_type": "router", "ip_address": "10.6.0.3", "status": "offline"},
    )

    response = client.get("/devices/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total_devices": 3,
        "online_count": 1,
        "offline_count": 2,
        "device_types": ["router", "server"],
    }


def test_device_probe_success_has_no_persistence_side_effects() -> None:
    created = client.post(
        "/devices",
        json={"name": "Probe Router", "device_type": "router", "ip_address": "10.8.0.1", "status": "online"},
    )
    assert created.status_code == 201
    device_id = created.json()["device_id"]

    probed = client.get(f"/devices/{device_id}/probe")

    assert probed.status_code == 200
    assert probed.json() == {
        "device_id": str(device_id),
        "reachable": True,
        "simulated": True,
    }
    assert client.get(f"/devices/{device_id}").json()["status"] == "online"
    assert client.get("/alerts").json() == []


def test_device_probe_missing_returns_404() -> None:
    probed = client.get("/devices/99999/probe")

    assert probed.status_code == 404
    assert probed.json() == {"detail": "Device ID 99999 not found"}


def test_service_empty_device_summary() -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)

    summary = service.get_device_summary()

    assert summary.total_devices == 0
    assert summary.online_count == 0
    assert summary.offline_count == 0
    assert summary.device_types == []


def test_service_populated_summary_has_unique_sorted_types() -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)

    service.register(3, DeviceCreate(name="Router", device_type="router", ip_address="10.9.0.1", status="online"))
    service.register(7, DeviceCreate(name="Server", device_type="server", ip_address="10.9.0.2", status="offline"))
    service.register(9, DeviceCreate(name="Router Two", device_type="router", ip_address="10.9.0.3", status="offline"))

    summary = service.get_device_summary()

    assert summary.total_devices == 3
    assert summary.online_count == 1
    assert summary.offline_count == 2
    assert summary.device_types == ["router", "server"]


def test_service_duplicate_device_raises_domain_exception() -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    payload = DeviceCreate(name="Router", device_type="router", ip_address="10.10.0.1", status="online")

    service.register(12, payload)

    with pytest.raises(DeviceAlreadyExistsError, match="Device ID 12 already exists"):
        service.register(12, payload)


def test_service_missing_device_raises_domain_exception() -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)

    with pytest.raises(DeviceNotFoundError, match="Device ID 404 not found"):
        service.get(404)

    with pytest.raises(DeviceNotFoundError, match="Device ID 404 not found"):
        service.update_status(404, StatusUpdate(status="offline"))
