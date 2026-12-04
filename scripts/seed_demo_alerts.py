import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.db.models import AlertRow, DeviceRow


DEMO_PREFIX = "DEMO ALERT [NETPULSE HANDS-ON 7]:"
DEMO_ALERTS = (
    (16, f"{DEMO_PREFIX} Core router packet loss detected", datetime(2026, 12, 3, 10, 0, tzinfo=UTC)),
    (16, f"{DEMO_PREFIX} Core router latency threshold exceeded", datetime(2026, 12, 3, 10, 5, tzinfo=UTC)),
    (2, f"{DEMO_PREFIX} Branch router connectivity restored", datetime(2026, 12, 3, 10, 2, tzinfo=UTC)),
    (8, f"{DEMO_PREFIX} Branch switch interface flapping", datetime(2026, 12, 3, 10, 3, tzinfo=UTC)),
)


def seed_demo_alerts(session: Session) -> list[int]:
    required_device_ids = {device_id for device_id, _, _ in DEMO_ALERTS}
    existing_device_ids = set(session.scalars(
        select(DeviceRow.device_id).where(DeviceRow.device_id.in_(required_device_ids))
    ))
    missing_device_ids = sorted(required_device_ids - existing_device_ids)
    if missing_device_ids:
        raise ValueError(f"Demo alerts require existing device IDs: {missing_device_ids}")

    messages = [message for _, message, _ in DEMO_ALERTS]
    existing_messages = set(session.scalars(
        select(AlertRow.message).where(AlertRow.message.in_(messages))
    ))
    rows = [
        AlertRow(device_id=device_id, message=message, timestamp=timestamp)
        for device_id, message, timestamp in DEMO_ALERTS
        if message not in existing_messages
    ]
    session.add_all(rows)
    session.flush()
    return [row.id for row in rows]


def cleanup_demo_alerts(session: Session) -> list[int]:
    rows = session.scalars(
        select(AlertRow)
        .where(AlertRow.message.startswith(DEMO_PREFIX))
        .order_by(AlertRow.id)
    ).all()
    alert_ids = [row.id for row in rows]
    for row in rows:
        session.delete(row)
    session.flush()
    return alert_ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or remove only NetPulse Hands-on 7 demo alerts.")
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="delete only alerts whose message has the Hands-on 7 demo marker",
    )
    args = parser.parse_args()

    with SessionLocal.begin() as session:
        if args.cleanup:
            alert_ids = cleanup_demo_alerts(session)
            print(f"Removed demo alert IDs: {alert_ids or 'none'}")
        else:
            alert_ids = seed_demo_alerts(session)
            print(f"Inserted demo alert IDs: {alert_ids or 'none; already seeded'}")


if __name__ == "__main__":
    main()