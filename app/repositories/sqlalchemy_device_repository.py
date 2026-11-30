from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate


class SQLAlchemyDeviceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_device(row: DeviceRow) -> DeviceResponse:
        return DeviceResponse(
            device_id=row.device_id,
            name=row.name,
            device_type=row.device_type,
            ip_address=row.ip_address,
            status=row.status,
        )

    @staticmethod
    def _to_alert(row: AlertRow) -> AlertResponse:
        return AlertResponse(
            device_id=row.device_id,
            message=row.message,
            timestamp=row.timestamp,
        )

    def add_device(self, data: DeviceCreate, device_id: int | None = None) -> DeviceResponse:
        if device_id is None:
            highest_id = self._session.scalar(select(func.max(DeviceRow.device_id)))
            assigned_id = (highest_id or 0) + 1
        else:
            assigned_id = device_id

        existing = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == assigned_id)
        )
        if existing is not None:
            raise ValueError(f"Device ID {assigned_id} already exists")

        row = DeviceRow(
            device_id=assigned_id,
            name=data.name,
            device_type=data.device_type,
            ip_address=data.ip_address,
            status=data.status,
        )
        self._session.add(row)
        self._session.flush()
        return self._to_device(row)

    def list_devices(self) -> list[DeviceResponse]:
        rows = self._session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
        return [self._to_device(row) for row in rows]

    def get_device(self, device_id: int) -> DeviceResponse | None:
        row = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        return self._to_device(row) if row is not None else None

    def update_status(self, device_id: int, data: StatusUpdate) -> DeviceResponse | None:
        row = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None

        row.status = data.status
        self._session.flush()
        return self._to_device(row)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        row = AlertRow(
            device_id=alert.device_id,
            message=alert.message,
            timestamp=alert.timestamp,
        )
        self._session.add(row)
        self._session.flush()
        return self._to_alert(row)

    def list_alerts(self) -> list[AlertResponse]:
        rows = self._session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
        return [self._to_alert(row) for row in rows]

    def delete(self, device_id: int) -> DeviceResponse | None:
        row = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None

        result = self._to_device(row)
        self._session.delete(row)
        self._session.flush()
        return result

    def clear(self) -> None:
        for row in self._session.scalars(select(DeviceRow)).all():
            self._session.delete(row)
        for row in self._session.scalars(select(AlertRow)).all():
            self._session.delete(row)
        self._session.flush()
