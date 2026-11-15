"""Security tests for the configured Clerk school organization."""

from pathlib import Path
import sys

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

# Make the backend package importable when pytest is started from
# the SmartSchedule-AI project root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "legacy" / "backend-fastapi"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from auth import AuthUser, require_school_admin
from config import settings
from routers.phase2 import router as phase2_router


EXPECTED_ORGANIZATION_ID = "org_test_school_123"


@pytest.fixture
def configured_school_organization(monkeypatch):
    monkeypatch.setattr(
        settings,
        "CLERK_ORGANIZATION_ID",
        EXPECTED_ORGANIZATION_ID,
    )


def test_matching_school_organization_admin_is_allowed(
    configured_school_organization,
):
    user = AuthUser(
        id="user_school_admin",
        role="admin",
        claims={
            "o": {
                "id": EXPECTED_ORGANIZATION_ID,
                "rol": "admin",
            }
        },
    )

    assert require_school_admin(user) is user


def test_wrong_school_organization_admin_is_rejected(
    configured_school_organization,
):
    user = AuthUser(
        id="user_other_school_admin",
        role="admin",
        claims={
            "o": {
                "id": "org_another_school_456",
                "rol": "admin",
            }
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        require_school_admin(user)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == (
        "Access to this school organization is denied."
    )


def test_missing_organization_claim_is_rejected(
    configured_school_organization,
):
    user = AuthUser(
        id="user_without_org",
        role="admin",
        claims={},
    )

    with pytest.raises(HTTPException) as exc_info:
        require_school_admin(user)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == (
        "School organization membership is required."
    )


def test_normal_school_member_is_rejected(
    configured_school_organization,
):
    user = AuthUser(
        id="user_school_member",
        role="user",
        claims={
            "o": {
                "id": EXPECTED_ORGANIZATION_ID,
                "rol": "member",
            }
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        require_school_admin(user)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == (
        "School organization administrator role required."
    )


def test_organization_admin_must_also_have_application_admin_role(
    configured_school_organization,
):
    # This protects against an inconsistent/misconfigured AuthUser role.
    user = AuthUser(
        id="user_inconsistent_role",
        role="user",
        claims={
            "o": {
                "id": EXPECTED_ORGANIZATION_ID,
                "rol": "org:admin",
            }
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        require_school_admin(user)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Administrator role required."


def test_missing_school_organization_configuration_fails_closed(
    monkeypatch,
):
    monkeypatch.setattr(settings, "CLERK_ORGANIZATION_ID", None)

    user = AuthUser(
        id="user_school_admin",
        role="admin",
        claims={
            "o": {
                "id": EXPECTED_ORGANIZATION_ID,
                "rol": "admin",
            }
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        require_school_admin(user)

    assert exc_info.value.status_code == 503


def test_every_phase2_route_requires_school_admin():
    """Ensure no Phase 2 route is accidentally left on require_admin
    or without the school-organization administrator dependency.
    """

    routes = [
        route
        for route in phase2_router.routes
        if isinstance(route, APIRoute)
    ]

    assert routes, "Expected Phase 2 API routes to be registered."

    unprotected_routes = []

    for route in routes:
        dependency_calls = {
            dependency.call
            for dependency in route.dependant.dependencies
        }

        if require_school_admin not in dependency_calls:
            unprotected_routes.append(
                f"{','.join(sorted(route.methods or []))} {route.path}"
            )

    assert not unprotected_routes, (
        "These Phase 2 routes do not directly require "
        "require_school_admin: "
        + "; ".join(unprotected_routes)
    )
