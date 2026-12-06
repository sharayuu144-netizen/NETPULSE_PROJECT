import asyncio
import io
import json
import logging
import re
from datetime import datetime, UTC

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from fastapi import Request
from pydantic import ValidationError

from app.main import app
from app.models import AlertResponse, DeviceCreate, StatusUpdate
from app.db.database import Base, get_session
from app.db.models import DeviceRow, AlertRow
from app.repositories import InMemoryDeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes.devices import get_device_service
from app.auth import get_current_user, require_admin
from app.db.models import UserRow
from app.services.probe import simulate_device_probe
from app.logging_config import configure_logging, redact_sensitive_fields
from app.middleware.request_id import request_id_middleware
from app.services import device_service
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)
from scripts import seed_devices
from scripts import seed_demo_alerts


def test_seed_exact_devices_and_repeat_run(temp_db):
    _, factory = temp_db
    expected = [
        ("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
        ("Branch-Router-02", "router", "192.168.60.12", "offline"),
        ("Office-Router-03", "router", "192.168.60.13", "online"),
        ("Edge-Router-04", "router", "192.168.60.14", "online"),
        ("Lab-Router-05", "router", "192.168.60.15", "offline"),
        ("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
        ("Floor-Switch-02", "switch", "10.20.60.22", "online"),
        ("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
        ("Lab-Switch-04", "switch", "10.20.60.24", "online"),
        ("Access-Switch-05", "switch", "10.20.60.25", "online"),
        ("App-Server-01", "server", "172.16.60.31", "online"),
        ("Database-Server-02", "server", "172.16.60.32", "online"),
        ("Backup-Server-03", "server", "172.16.60.33", "offline"),
        ("File-Server-04", "server", "172.16.60.34", "online"),
        ("Monitoring-Server-05", "server", "172.16.60.35", "online"),
    ]
    with factory.begin() as session:
        assert seed_devices.seed_devices(session) == (15, 0)
    with factory.begin() as session:
        repository = SQLAlchemyDeviceRepository(session)
        original = repository.list_devices()
        assert [(device.name, device.device_type, device.ip_address, device.status) for device in original] == expected
        assert seed_devices.seed_devices(session) == (0, 15)
        assert repository.list_devices() == original
        assert repository.list_alerts() == []


def test_seed_preserves_existing_devices_and_skips_name_or_ip_collisions(temp_db):
    _, factory = temp_db
    with factory.begin() as session:
        repository = SQLAlchemyDeviceRepository(session)
        original = [
            repository.add_device(DeviceCreate(name="Existing Device", device_type="server", ip_address="10.0.0.1"), device_id=100),
            repository.add_device(DeviceCreate(name="Cisco-Core-Router-01", device_type="router", ip_address="10.0.0.2", status="offline"), device_id=200),
            repository.add_device(DeviceCreate(name="Renamed Branch", device_type="switch", ip_address="192.168.60.12"), device_id=300),
        ]
    with factory.begin() as session:
        assert seed_devices.seed_devices(session) == (13, 2)
    with factory.begin() as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert len(repository.list_devices()) == 16
        for device in original:
            assert repository.get_device(device.device_id) == device
        assert all(device.device_id > 300 for device in repository.list_devices()[3:])
        assert seed_devices.seed_devices(session) == (0, 15)


def test_seed_main_reports_counts_and_commits(temp_db, monkeypatch, capsys):
    engine, factory = temp_db
    monkeypatch.setattr(seed_devices, "engine", engine)
    monkeypatch.setattr(seed_devices, "SessionLocal", factory)

    seed_devices.main()
    assert "Inserted: 15; skipped: 0" in capsys.readouterr().out
    seed_devices.main()
    assert "Inserted: 0; skipped: 15" in capsys.readouterr().out
    with factory() as session:
        assert len(SQLAlchemyDeviceRepository(session).list_devices()) == 15


def test_demo_alert_seed_is_idempotent_and_cleanup_is_scoped(temp_db):
    _, factory = temp_db
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=16, name="Demo Router", device_type="router", ip_address="10.0.0.16", status="online"),
            DeviceRow(device_id=2, name="Demo Branch Router", device_type="router", ip_address="10.0.0.2", status="offline"),
            DeviceRow(device_id=8, name="Demo Switch", device_type="switch", ip_address="10.0.0.8", status="offline"),
            AlertRow(device_id=2, message="Existing non-demo alert", timestamp=datetime(2026, 1, 1)),
        ])
    with factory.begin() as session:
        first_ids = seed_demo_alerts.seed_demo_alerts(session)
    with factory.begin() as session:
        assert seed_demo_alerts.seed_demo_alerts(session) == []
        demo_rows = session.scalars(
            select(AlertRow).where(AlertRow.message.startswith(seed_demo_alerts.DEMO_PREFIX))
        ).all()
        assert [row.id for row in demo_rows] == first_ids
        assert len(demo_rows) == 4
        assert sum(row.device_id == 16 for row in demo_rows) == 2
        assert all(session.get(DeviceRow, device_id) is not None for device_id in (2, 8, 16))
        assert seed_demo_alerts.cleanup_demo_alerts(session) == first_ids
    with factory() as session:
        alerts = session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
        assert [(row.device_id, row.message) for row in alerts] == [(2, "Existing non-demo alert")]
        assert [device.device_id for device in session.scalars(select(DeviceRow).order_by(DeviceRow.device_id))] == [2, 8, 16]


def test_demo_alert_seed_fails_without_modifying_alerts_when_device_missing(temp_db):
    _, factory = temp_db
    with factory.begin() as session:
        session.add(DeviceRow(device_id=16, name="Only Device", device_type="router", ip_address="10.0.0.16", status="online"))
    with factory.begin() as session:
        with pytest.raises(ValueError, match="require existing device IDs"):
            seed_demo_alerts.seed_demo_alerts(session)
        assert session.scalar(select(func.count(AlertRow.id))) == 0

def capture_netpulse_json():
    configure_logging()
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    formatter = logging.getLogger("netpulse").handlers[0].formatter
    handler.setFormatter(formatter)

    netpulse = logging.getLogger("netpulse")
    netpulse.handlers = [handler]
    netpulse.propagate = False
    for name in ("netpulse.service", "netpulse.event", "netpulse.exception", "netpulse.middleware"):
        child = logging.getLogger(name)
        child.handlers = []
        child.propagate = True

    return stream


@pytest.fixture
def temp_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    yield engine, factory
    engine.dispose()


@pytest.fixture
def client(temp_db):
    engine, factory = temp_db
    configure_logging()

    def get_test_session():
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = get_test_session

    def get_test_user():
        return UserRow(id=1, username="test-admin", hashed_password="test", role="admin", is_active=True)

    app.dependency_overrides[get_current_user] = get_test_user
    app.dependency_overrides[require_admin] = get_test_user

    yield TestClient(app)

    app.dependency_overrides.clear()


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


def test_alerts_route(client: TestClient) -> None:
    response = client.get("/alerts")

    assert response.status_code == 200
    assert response.json() == []


def test_domain_exception_responses(client: TestClient) -> None:
    missing = client.get("/devices/99999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Device ID 99999 not found"}


def test_request_validation_returns_422(client: TestClient) -> None:
    invalid = client.post(
        "/devices",
        json={"name": "Invalid", "device_type": "router", "ip_address": "not-an-ip"},
    )

    assert invalid.status_code == 422


@pytest.mark.parametrize(
    ("payload", "field", "message"),
    [
        ({"device_type": "router", "ip_address": "192.168.1.1"}, "name", "Field required"),
        ({"name": "", "device_type": "router", "ip_address": "192.168.1.1"}, "name", "at least 1 character"),
        ({"name": "   ", "device_type": "router", "ip_address": "192.168.1.1"}, "name", "non-whitespace"),
        ({"name": "x" * 101, "device_type": "router", "ip_address": "192.168.1.1"}, "name", "at most 100 characters"),
        ({"name": "Router", "ip_address": "192.168.1.1"}, "device_type", "Field required"),
        ({"name": "Router", "device_type": "printer", "ip_address": "192.168.1.1"}, "device_type", "router"),
        ({"name": "Router", "device_type": "router"}, "ip_address", "Field required"),
        ({"name": "Router", "device_type": "router", "ip_address": "999.1.1.1"}, "ip_address", "valid IPv4"),
        ({"name": "Router", "device_type": "router", "ip_address": "::1"}, "ip_address", "valid IPv4"),
        ({"name": "Router", "device_type": "router", "ip_address": "192.168.1.1", "status": "unknown"}, "status", "online"),
    ],
)
def test_registration_validation_details(client: TestClient, payload, field, message) -> None:
    response = client.post("/devices", json=payload)

    assert response.status_code == 422
    assert any(error["loc"][-1] == field and message in error["msg"] for error in response.json()["detail"])


def test_registration_persists_and_preserves_duplicate_name_and_ip_policy(client: TestClient, temp_db) -> None:
    payload = {"name": "Core Router", "device_type": "router", "ip_address": "192.168.1.1"}
    first = client.post("/devices", json=payload, headers={"X-Request-ID": "registration-test"})
    second = client.post("/devices", json=payload)

    assert first.status_code == second.status_code == 201
    assert first.headers["X-Request-ID"] == "registration-test"
    assert first.json() == {"device_id": 1, **payload, "status": "online"}
    assert second.json() == {"device_id": 2, **payload, "status": "online"}
    _, factory = temp_db
    with factory() as session:
        assert [device.model_dump() for device in SQLAlchemyDeviceRepository(session).list_devices()] == [
            first.json(), second.json()
        ]


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_vite_cors_registration_access(client: TestClient, origin: str) -> None:
    preflight = client.options(
        "/devices",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin

    response = client.post(
        "/devices",
        json={"name": "Vite Router", "device_type": "router", "ip_address": "192.168.1.1"},
        headers={"Origin": origin, "X-Request-ID": "vite-registration"},
    )
    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-expose-headers"] == "X-Request-ID"
    assert response.headers["X-Request-ID"] == "vite-registration"


def test_vite_cors_rejects_other_origins(client: TestClient) -> None:
    response = client.options(
        "/devices",
        headers={
            "Origin": "http://example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_device_crud(client: TestClient) -> None:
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


@pytest.mark.parametrize(
    ("params", "expected_ids"),
    [
        ({}, [2, 5, 9]),
        ({"status": "offline"}, [5, 9]),
        ({"device_type": "router"}, [2, 9]),
        ({"search": "CORE"}, [2, 5]),
        ({"search": "10.20.0.9"}, [9]),
        ({"status": "offline", "device_type": "router", "search": "edge"}, [9]),
        ({"search": "missing"}, []),
        ({"limit": 2}, [2, 5]),
        ({"limit": 1, "offset": 1}, [5]),
        ({"status": "offline", "limit": 1, "offset": 1}, [9]),
        ({"offset": 1}, [5]),
        ({"offset": 10}, []),
        ({"limit": 100, "offset": 0}, [2, 5, 9]),
    ],
)
def test_list_devices_filters_and_pagination(client, temp_db, monkeypatch, params, expected_ids):
    _, factory = temp_db
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=9, name="Edge Router", device_type="router", ip_address="10.20.0.9", status="offline"),
            DeviceRow(device_id=2, name="Core Router", device_type="router", ip_address="10.20.0.2", status="online"),
            DeviceRow(device_id=5, name="Core Server", device_type="server", ip_address="10.20.0.5", status="offline"),
        ])
    monkeypatch.setattr(device_service, "DEFAULT_PAGE_SIZE", 1, raising=False)
    stream = capture_netpulse_json()

    response = client.get("/devices", params=params, headers={"X-Request-ID": "device-list-test"})

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert [device["device_id"] for device in response.json()] == expected_ids
    assert response.headers["X-Request-ID"] == "device-list-test"
    events = [json.loads(line) for line in stream.getvalue().splitlines() if line.startswith("{")]
    assert any(event.get("event") == "request_completed" and event.get("request_id") == "device-list-test" for event in events)


@pytest.mark.parametrize(
    ("params", "expected_ids"),
    [
        ({"status": "online"}, [1, 3]),
        ({"status": "offline"}, [2]),
        ({"device_type": "router"}, [1]),
        ({"device_type": "switch"}, [2]),
        ({"device_type": "server"}, [3]),
        ({"status": "offline", "device_type": "switch", "search": "10.20"}, [2]),
        ({"status": "online", "device_type": "switch"}, []),
    ],
)
def test_list_devices_all_status_and_type_filters(client, temp_db, params, expected_ids):
    _, factory = temp_db
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=3, name="Server", device_type="server", ip_address="10.20.0.3", status="online"),
            DeviceRow(device_id=1, name="Router", device_type="router", ip_address="10.20.0.1", status="online"),
            DeviceRow(device_id=2, name="Switch", device_type="switch", ip_address="10.20.0.2", status="offline"),
        ])

    response = client.get("/devices", params=params)

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert [device["device_id"] for device in response.json()] == expected_ids


@pytest.mark.parametrize("params", [{"status": "unknown"}, {"device_type": "printer"}])
def test_list_devices_rejects_invalid_filters(client, params):
    response = client.get("/devices", params=params)

    assert response.status_code == 422
    assert "X-Request-ID" in response.headers


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_list_devices_rejects_invalid_pagination(client, params):
    response = client.get("/devices", params=params)

    assert response.status_code == 422
    assert "X-Request-ID" in response.headers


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


def test_http_offline_transition_creates_one_alert(client: TestClient) -> None:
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


def test_device_summary_counts_and_unique_sorted_types(client: TestClient) -> None:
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


def test_device_probe_success_has_no_persistence_side_effects(client: TestClient) -> None:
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


def test_logging_configuration_is_idempotent() -> None:
    configure_logging()
    configure_logging()

    logger = logging.getLogger("netpulse")
    assert logger.level == logging.INFO


def test_service_logs_registration_and_unknown_device(caplog: pytest.LogCaptureFixture) -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)

    logger = logging.getLogger("netpulse.service")
    logger.handlers = [caplog.handler]
    logger.propagate = False

    with caplog.at_level(logging.INFO, logger="netpulse.service"):
        service.register(
            81,
            DeviceCreate(name="Logged Router", device_type="router", ip_address="10.16.0.1"),
        )

    assert "'event': 'device_registered'" in caplog.text
    assert "'device_id': 81" in caplog.text
    assert "'level': 'info'" in caplog.text
    assert "'timestamp':" in caplog.text

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="netpulse.service"):
        with pytest.raises(DeviceNotFoundError):
            service.get(999)

    assert "device_not_found" not in caplog.text
    logger.handlers = []
    logger.propagate = True


def test_redaction_masks_sensitive_fields() -> None:
    event = {
        "token": "DEMO-DO-NOT-USE",
        "device_id": "RTRTEST",
        "Authorization": "Bearer DEMO-DO-NOT-USE",
    }

    redacted = redact_sensitive_fields(None, None, event)

    assert redacted["token"] == "***"
    assert redacted["device_id"] == "RTRTEST"
    assert redacted["Authorization"] == "***"


def test_request_id_supplied_generated_and_invalid(client: TestClient) -> None:
    stream = capture_netpulse_json()
    supplied = client.get("/health", headers={"X-Request-ID": "lab-trace-401"})
    assert supplied.headers["X-Request-ID"] == "lab-trace-401"

    generated = client.get("/health")
    generated_id = generated.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", generated_id)

    invalid = client.get("/health", headers={"X-Request-ID": "bad value/secret"})
    invalid_id = invalid.headers["X-Request-ID"]
    assert invalid_id != "bad value/secret"
    assert re.fullmatch(r"[0-9a-f]{32}", invalid_id)

    lines = [line for line in stream.getvalue().splitlines() if line.strip().startswith("{")]
    events = [json.loads(line) for line in lines]

    completed = [event for event in events if event.get("event") == "request_completed"]
    assert len(completed) >= 3
    assert any(event.get("request_id") == "lab-trace-401" for event in completed)
    assert all("timestamp" in event and "level" in event for event in completed)


def test_domain_error_warning_and_request_completion(client: TestClient) -> None:
    stream = capture_netpulse_json()
    payload = {
        "name": "Duplicate Router",
        "device_type": "router",
        "ip_address": "10.17.0.1",
        "status": "online",
    }
    class DuplicateService:
        def create_device(self, data):
            raise DeviceAlreadyExistsError("Device ID 1 already exists")

    app.dependency_overrides[get_device_service] = lambda: DuplicateService()
    duplicate = client.post("/devices", json=payload, headers={"X-Request-ID": "duplicate-trace-1"})
    app.dependency_overrides.pop(get_device_service, None)
    assert duplicate.status_code == 409

    missing = client.get("/devices/99999", headers={"X-Request-ID": "missing-trace-1"})
    assert missing.status_code == 404

    lines = [line for line in stream.getvalue().splitlines() if line.strip().startswith("{")]
    events = [json.loads(line) for line in lines]

    warnings = [
        event for event in events
        if event.get("event") == "domain_error"
        and event.get("error_type") == "device_not_found"
        and event.get("request_id") == "missing-trace-1"
    ]
    assert len(warnings) == 1
    assert warnings[0]["level"] == "warning"
    assert warnings[0]["device_id"] == 99999

    duplicate_warnings = [
        event for event in events
        if event.get("event") == "domain_error"
        and event.get("error_type") == "device_already_exists"
        and event.get("request_id") == "duplicate-trace-1"
    ]
    assert len(duplicate_warnings) == 1
    assert duplicate_warnings[0]["level"] == "warning"


def test_unexpected_exception_logs_error_and_one_completion() -> None:
    stream = capture_netpulse_json()
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/health",
            "headers": [(b"x-request-id", b"lab-error-1")],
            "query_string": b"token=DO-NOT-LOG",
            "server": ("test", 80),
            "scheme": "http",
            "root_path": "",
            "app": app,
        }
    )

    async def failing_call_next(request):
        raise RuntimeError("raw secret-like exception text")

    with pytest.raises(RuntimeError):
        asyncio.run(request_id_middleware(request, failing_call_next))

    lines = [line for line in stream.getvalue().splitlines() if line.strip().startswith("{")]
    events = [json.loads(line) for line in lines]

    errors = [event for event in events if event.get("event") == "unhandled_exception"]
    completions = [event for event in events if event.get("event") == "request_completed"]

    assert len(errors) == 1
    assert errors[0]["level"] == "error"
    assert errors[0]["exception_type"] == "RuntimeError"
    assert "stack_trace" in errors[0]
    assert "raw secret-like exception text" not in json.dumps(errors[0])
    assert "token=DO-NOT-LOG" not in json.dumps(events)
    assert len(completions) == 1


def test_lab_trace_offline_workflow_events(client: TestClient) -> None:
    stream = capture_netpulse_json()
    created = client.post(
        "/devices",
        json={"name":"Trace Router", "device_type":"router", "ip_address":"10.18.0.1", "status":"online"},
        headers={"X-Request-ID":"lab-trace-401"},
    )
    assert created.status_code == 201
    device_id = created.json()["device_id"]

    first = client.patch(
        f"/devices/{device_id}/status",
        json={"status":"offline"},
        headers={"X-Request-ID":"lab-trace-401"},
    )
    repeated = client.patch(
        f"/devices/{device_id}/status",
        json={"status":"offline"},
        headers={"X-Request-ID":"lab-trace-401"},
    )
    assert first.status_code == 200
    assert repeated.status_code == 200

    lines = [line for line in stream.getvalue().splitlines() if line.strip().startswith("{")]
    events = [json.loads(line) for line in lines]

    status_events = [event for event in events if event.get("event") == "device_status_changed" and event.get("request_id") == "lab-trace-401"]
    alert_events = [event for event in events if event.get("event") == "offline_alert_created" and event.get("request_id") == "lab-trace-401"]
    completed = [event for event in events if event.get("event") == "request_completed" and event.get("request_id") == "lab-trace-401"]

    assert len(status_events) == 2
    assert len(alert_events) == 1
    assert len(completed) >= 3
    assert len(client.get("/alerts", headers={"X-Request-ID":"lab-trace-401"}).json()) == 1


def test_async_probe_uses_asyncio_run() -> None:
    result = asyncio.run(simulate_device_probe("7"))

    assert result == {
        "device_id": "7",
        "reachable": True,
        "simulated": True,
    }


def test_device_probe_missing_returns_404(client: TestClient) -> None:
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


def test_sqlalchemy_repository_contract(temp_db) -> None:
    engine, factory = temp_db

    with factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        created = repository.add_device(
            DeviceCreate(name="DB Router", device_type="router", ip_address="10.11.0.1", status="online"),
            device_id=20,
        )

        assert created.device_id == 20
        assert repository.get_device(20) == created
        assert repository.list_devices() == [created]

        updated = repository.update_status(20, StatusUpdate(status="offline"))
        assert updated is not None
        assert updated.status == "offline"

        alert = repository.save_alert(
            AlertResponse(
                device_id=20,
                message="Device 20 changed status to offline",
                timestamp=datetime.now(UTC),
            )
        )
        assert repository.list_alerts()[0].device_id == alert.device_id

        session.commit()
        assert repository.delete(20) == updated
        session.commit()
        assert repository.get_device(20) is None


def test_sqlalchemy_device_analytics_queries(temp_db) -> None:
    _, factory = temp_db
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=1, name="Router", device_type="router", ip_address="10.0.0.1", status="online"),
            DeviceRow(device_id=2, name="Switch", device_type="switch", ip_address="10.0.0.2", status="offline"),
            DeviceRow(device_id=3, name="Server", device_type="server", ip_address="10.0.0.3", status="online"),
            DeviceRow(device_id=4, name="Second Router", device_type="router", ip_address="10.0.0.4", status="online"),
            AlertRow(id=1, device_id=1, message="older", timestamp=datetime(2026, 1, 1)),
            AlertRow(id=2, device_id=1, message="tied first", timestamp=datetime(2026, 1, 2)),
            AlertRow(id=3, device_id=1, message="tied latest", timestamp=datetime(2026, 1, 2)),
            AlertRow(id=4, device_id=2, message="switch alert", timestamp=datetime(2026, 1, 3)),
            AlertRow(id=5, device_id=999, message="orphan", timestamp=datetime(2026, 1, 4)),
            AlertRow(id=6, device_id=1, message="higher ID but older", timestamp=datetime(2025, 1, 1)),
        ])
    with factory() as session:
        analytics = SQLAlchemyDeviceRepository(session).get_device_analytics()
        assert (analytics.total_devices, analytics.online_count, analytics.offline_count) == (4, 3, 1)
        assert [(group.device_type, group.status, group.count) for group in analytics.counts_by_type_and_status] == [
            ("router", "online", 2), ("server", "online", 1), ("switch", "offline", 1)
        ]
        assert analytics.total_alerts == 6
        assert [(item.device_id, item.alert_count) for item in analytics.alert_counts_per_device] == [(1, 4), (2, 1), (3, 0), (4, 0)]
        assert [(item.device_id, item.alert_count) for item in analytics.repeated_alert_devices] == [(1, 4)]
        assert [(item.device_id, item.alert_id, item.message) for item in analytics.latest_alerts] == [
            (2, 4, "switch alert"), (1, 3, "tied latest")
        ]


def test_device_analytics_endpoint_empty(client: TestClient) -> None:
    response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-empty"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-empty"
    assert response.json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "counts_by_type_and_status": [],
        "total_alerts": 0,
        "alert_counts_per_device": [],
        "repeated_alert_devices": [],
        "latest_alerts": [],
    }


def test_device_analytics_endpoint_with_only_orphan_alerts(client: TestClient, temp_db) -> None:
    _, factory = temp_db
    with factory.begin() as session:
        session.add(AlertRow(device_id=999, message="orphan", timestamp=datetime(2026, 1, 1)))

    response = client.get("/analytics/devices")

    assert response.status_code == 200
    assert response.json()["total_devices"] == 0
    assert response.json()["total_alerts"] == 1
    assert response.json()["alert_counts_per_device"] == []
    assert response.json()["repeated_alert_devices"] == []
    assert response.json()["latest_alerts"] == []


def test_device_analytics_endpoint_is_read_only(client: TestClient, temp_db) -> None:
    _, factory = temp_db
    with factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=1, name="Router", device_type="router", ip_address="10.0.0.1", status="offline"),
            DeviceRow(device_id=2, name="Server", device_type="server", ip_address="10.0.0.2", status="online"),
            AlertRow(id=1, device_id=1, message="first", timestamp=datetime(2026, 1, 1)),
            AlertRow(id=2, device_id=1, message="latest", timestamp=datetime(2026, 1, 2)),
        ])
    before_devices = client.get("/devices").json()
    before_alerts = client.get("/alerts").json()
    stream = capture_netpulse_json()

    response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-read"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-read"
    assert response.json() == {
        "total_devices": 2,
        "online_count": 1,
        "offline_count": 1,
        "counts_by_type_and_status": [
            {"device_type": "router", "status": "offline", "count": 1},
            {"device_type": "server", "status": "online", "count": 1},
        ],
        "total_alerts": 2,
        "alert_counts_per_device": [
            {"device_id": 1, "name": "Router", "alert_count": 2},
            {"device_id": 2, "name": "Server", "alert_count": 0},
        ],
        "repeated_alert_devices": [{"device_id": 1, "name": "Router", "alert_count": 2}],
        "latest_alerts": [
            {"alert_id": 2, "device_id": 1, "name": "Router", "message": "latest", "timestamp": "2026-01-02T00:00:00"}
        ],
    }
    assert client.get("/devices").json() == before_devices
    assert client.get("/alerts").json() == before_alerts
    events = [json.loads(line) for line in stream.getvalue().splitlines() if line.startswith("{")]
    assert any(event.get("event") == "request_completed" and event.get("request_id") == "analytics-read" for event in events)


def test_sqlalchemy_duplicate_and_missing_errors(temp_db) -> None:
    engine, factory = temp_db

    with factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        payload = DeviceCreate(
            name="Duplicate Router",
            device_type="router",
            ip_address="10.14.0.1",
            status="online",
        )

        repository.add_device(payload, device_id=40)
        session.commit()

        with pytest.raises(ValueError, match="Device ID 40 already exists"):
            repository.add_device(payload, device_id=40)

        assert repository.get_device(404) is None


def test_sqlalchemy_persists_across_separate_sessions(temp_db) -> None:
    engine, factory = temp_db

    with factory() as create_session:
        repository = SQLAlchemyDeviceRepository(create_session)
        repository.add_device(
            DeviceCreate(
                name="Persistent Server",
                device_type="server",
                ip_address="10.15.0.1",
                status="offline",
            ),
            device_id=50,
        )
        create_session.commit()

    with factory() as read_session:
        repository = SQLAlchemyDeviceRepository(read_session)

        assert repository.get_device(50) is not None
        assert repository.get_device(50).name == "Persistent Server"


def test_sqlalchemy_offline_change_rolls_back_status_and_alert(tmp_path) -> None:
    database_path = tmp_path / "rollback.db"
    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    temp_session = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def get_test_session():
        session = temp_session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    with temp_session() as setup_session:
        setup_repository = SQLAlchemyDeviceRepository(setup_session)
        setup_repository.add_device(
            DeviceCreate(
                name="Rollback Router",
                device_type="router",
                ip_address="10.13.0.1",
                status="online",
            ),
            device_id=30,
        )
        setup_session.commit()

    unit_of_work = get_test_session()
    session = next(unit_of_work)
    try:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        service.update_status(30, StatusUpdate(status="offline"))

        assert repository.get_device(30).status == "offline"
        assert len(repository.list_alerts()) == 1

        unit_of_work.throw(RuntimeError("deliberate test failure"))
    except RuntimeError:
        pass

    with temp_session() as verification_session:
        repository = SQLAlchemyDeviceRepository(verification_session)

        assert repository.get_device(30).status == "online"
        assert repository.list_alerts() == []
