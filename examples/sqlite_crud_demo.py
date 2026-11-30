import sys
import tempfile
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(
            f"sqlite:///{directory}/crud-demo.db",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            device = DeviceRow(
                device_id=1,
                name="Demo Router",
                device_type="router",
                ip_address="10.20.0.1",
                status="online",
            )
            session.add(device)
            session.commit()
            print("Create: inserted Demo Router")

            read_device = session.scalar(
                select(DeviceRow).where(DeviceRow.device_id == 1)
            )
            print(f"Read: {read_device.name}, status={read_device.status}")

            read_device.status = "offline"
            session.commit()
            print("Update: changed status to offline")

            session.delete(read_device)
            session.commit()
            print("Delete: removed Demo Router with session.delete()")

            remaining = session.scalar(select(DeviceRow))
            print(f"Verification: remaining device={remaining}")


if __name__ == "__main__":
    main()
