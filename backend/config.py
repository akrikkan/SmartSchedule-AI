"""Central environment-driven configuration. No secrets are hard-coded."""
import os
from dotenv import load_dotenv

load_dotenv()


def _csv(name: str) -> list:
    return [v.strip() for v in os.getenv(name, "").split(",") if v.strip()]


class Settings:
    # Database
    MONGO_URI = os.getenv("MONGO_URI")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "timetableDB")
    # Original code forced TLS (Atlas). Set MONGO_TLS=false for a plain local MongoDB.
    MONGO_TLS = os.getenv("MONGO_TLS", "true").lower() != "false"

    # CORS
    FRONTEND_URL = os.getenv("FRONTEND_URL")

    # Time
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Colombo")

    # Clerk JWT verification
    CLERK_JWKS_URL = os.getenv("CLERK_JWKS_URL")
    CLERK_ISSUER = os.getenv("CLERK_ISSUER")
    CLERK_AUTHORIZED_PARTIES = _csv("CLERK_AUTHORIZED_PARTIES")
    CLERK_AUDIENCE = os.getenv("CLERK_AUDIENCE")  # optional

    # Roles: comma-separated Clerk user IDs that are administrators.
    ADMIN_USER_IDS = _csv("ADMIN_USER_IDS")


settings = Settings()
