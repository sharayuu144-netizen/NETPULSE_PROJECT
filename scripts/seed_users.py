from sqlalchemy import select

from app.config import ENV_FILE
from app.db.database import Base, SessionLocal, engine
from app.db.models import UserRow
from app.security import hash_password


def seed_users(session) -> tuple[int, int]:
    import os
    from dotenv import load_dotenv

    load_dotenv(ENV_FILE)
    passwords = {
        "admin": os.getenv("DEMO_ADMIN_PASSWORD"),
        "viewer": os.getenv("DEMO_VIEWER_PASSWORD"),
    }
    if not passwords["admin"] or not passwords["viewer"]:
        raise RuntimeError("Set DEMO_ADMIN_PASSWORD and DEMO_VIEWER_PASSWORD in ignored .env")

    inserted = 0
    skipped = 0
    for username, role in (("admin", "admin"), ("viewer", "viewer")):
        password = passwords[role]
        if len(password) < 12:
            raise RuntimeError("Demo passwords must be at least 12 characters")
        existing = session.scalar(select(UserRow).where(UserRow.username == username))
        if existing is not None:
            skipped += 1
            continue
        session.add(UserRow(username=username, hashed_password=hash_password(password), role=role, is_active=True))
        inserted += 1
    session.commit()
    return inserted, skipped


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        inserted, skipped = seed_users(session)
    print(f"Inserted: {inserted}; skipped: {skipped}")


if __name__ == "__main__":
    main()
