import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
load_dotenv(ENV_FILE)


def _ensure_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY")
    if secret:
        return secret

    secret = secrets.token_urlsafe(48)
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    updated = [line for line in lines if not line.startswith("JWT_SECRET_KEY=")]
    updated.append(f"JWT_SECRET_KEY={secret}")
    ENV_FILE.write_text("\n".join(updated) + "\n", encoding="utf-8")
    os.environ["JWT_SECRET_KEY"] = secret
    return secret


JWT_SECRET_KEY = _ensure_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_MINUTES = 30
CORS_ORIGINS = [origin.strip() for origin in os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
).split(",") if origin.strip()]
