
"""Central environment-driven configuration.
No secrets are hard-coded.
"""

import os
from pathlib import Path
from dotenv import load_dotenv


# ---------------------------------------------------------
# ENVIRONMENT CONFIGURATION
# ---------------------------------------------------------

# Resolve the .env file located beside this config.py file.
BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

# Load backend environment variables.
# Keep existing process environment variables unless explicitly
# overridden by the backend .env file.
load_dotenv(dotenv_path=ENV_FILE, override=False)


# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------

def _csv(name: str) -> list[str]:
    """Read comma-separated environment variables."""
    return [
        value.strip()
        for value in os.getenv(name, "").split(",")
        if value.strip()
    ]


# ---------------------------------------------------------
# APPLICATION SETTINGS
# ---------------------------------------------------------

class Settings:

    # -----------------------------------------------------
    # DATABASE
    # -----------------------------------------------------

    MONGO_URI = os.getenv("MONGO_URI")

    MONGO_DB_NAME = os.getenv(
        "MONGO_DB_NAME",
        "timetableDB"
    )

    # Set MONGO_TLS=false for a plain local MongoDB.
    MONGO_TLS = (
        os.getenv("MONGO_TLS", "true").lower() != "false"
    )

    # -----------------------------------------------------
    # CORS
    # -----------------------------------------------------

    FRONTEND_URL = os.getenv("FRONTEND_URL")

    # -----------------------------------------------------
    # TIMEZONE
    # -----------------------------------------------------

    APP_TIMEZONE = os.getenv(
        "APP_TIMEZONE",
        "Asia/Colombo"
    )

    # -----------------------------------------------------
    # CLERK JWT AUTHENTICATION
    # -----------------------------------------------------

    CLERK_JWKS_URL = os.getenv("CLERK_JWKS_URL")

    CLERK_ISSUER = os.getenv("CLERK_ISSUER")

    CLERK_AUTHORIZED_PARTIES = _csv(
        "CLERK_AUTHORIZED_PARTIES"
    )

    CLERK_AUDIENCE = os.getenv("CLERK_AUDIENCE")

    # -----------------------------------------------------
    # CLERK ORGANIZATION / TENANT ISOLATION
    # -----------------------------------------------------

    # Organization assigned to the SmartSchedule school tenant.
    CLERK_ORGANIZATION_ID = os.getenv(
        "CLERK_ORGANIZATION_ID"
    )

    # Existing SmartSchedule tenant identifier.
    SMARTSCHEDULE_TENANT_ID = os.getenv(
        "SMARTSCHEDULE_TENANT_ID",
        "kankeyanodai_al_aqsha"
    )

    # -----------------------------------------------------
    # ADMINISTRATOR ROLES
    # -----------------------------------------------------

    # Comma-separated Clerk user IDs allowed as administrators.
    ADMIN_USER_IDS = _csv("ADMIN_USER_IDS")


# ---------------------------------------------------------
# SETTINGS INSTANCE
# ---------------------------------------------------------

settings = Settings()


# ---------------------------------------------------------
# CONFIGURATION VALIDATION HELPERS
# ---------------------------------------------------------

def get_configuration_status() -> dict:
    """Return safe configuration status without exposing secrets."""

    return {
        "environment_file_exists": ENV_FILE.is_file(),
        "clerk_jwks_configured": bool(settings.CLERK_JWKS_URL),
        "clerk_issuer_configured": bool(settings.CLERK_ISSUER),
        "clerk_organization_configured": bool(
            settings.CLERK_ORGANIZATION_ID
        ),
        "tenant_id_configured": bool(
            settings.SMARTSCHEDULE_TENANT_ID
        ),
        "mongo_uri_configured": bool(settings.MONGO_URI),
        "mongo_writes_enabled": False,
    }
