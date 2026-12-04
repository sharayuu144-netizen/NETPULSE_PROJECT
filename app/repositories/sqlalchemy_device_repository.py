from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import AlertRow, DeviceRow
from app.models import (
    AlertResponse, DeviceAlertCount, DeviceAnalytics, DeviceCreate, DeviceResponse,
    DeviceTypeStatusCount, LatestDeviceAlert, StatusUpdate,
)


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

    def get_device_analytics(self) -> DeviceAnalytics:
        grouped_rows = self._session.execute(
            select(DeviceRow.device_type, DeviceRow.status, func.count(DeviceRow.device_id))
            .group_by(DeviceRow.device_type, DeviceRow.status)
            .order_by(DeviceRow.device_type, DeviceRow.status)
        ).all()
        grouped = [
            DeviceTypeStatusCount(device_type=device_type, status=status, count=count)
            for device_type, status, count in grouped_rows
        ]

        alert_count = func.count(AlertRow.id)
        counts_query = (
            select(DeviceRow.device_id, DeviceRow.name, alert_count.label("alert_count"))
            .outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
        )
        counts = [DeviceAlertCount(**row._mapping) for row in self._session.execute(
            counts_query.order_by(DeviceRow.device_id)
        )]
        repeated = [DeviceAlertCount(**row._mapping) for row in self._session.execute(
            counts_query.having(alert_count > 1).order_by(alert_count.desc(), DeviceRow.device_id)
        )]

        newer_alert = aliased(AlertRow)
        latest_ids = select(AlertRow.id).where(
            ~exists(select(newer_alert.id).where(
                newer_alert.device_id == AlertRow.device_id,
                or_(
                    newer_alert.timestamp > AlertRow.timestamp,
                    and_(newer_alert.timestamp == AlertRow.timestamp, newer_alert.id > AlertRow.id),
                ),
            ))
        ).subquery()
        latest_rows = self._session.execute(
            select(DeviceRow, AlertRow)
            .join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .join(latest_ids, AlertRow.id == latest_ids.c.id)
            .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
        ).all()
        latest = [
            LatestDeviceAlert(
                alert_id=alert.id, device_id=device.device_id, name=device.name,
                message=alert.message, timestamp=alert.timestamp,
            )
            for device, alert in latest_rows
        ]
        return DeviceAnalytics(
            total_devices=sum(group.count for group in grouped),
            online_count=sum(group.count for group in grouped if group.status == "online"),
            offline_count=sum(group.count for group in grouped if group.status == "offline"),
            counts_by_type_and_status=grouped,
            total_alerts=self._session.scalar(select(func.count(AlertRow.id))) or 0,
            alert_counts_per_device=counts,
            repeated_alert_devices=repeated,
            latest_alerts=latest,
        )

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
