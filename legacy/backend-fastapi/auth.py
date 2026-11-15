"""Clerk session-token verification and role handling.

Features:
- Swagger HTTP Bearer authentication.
- Clerk JWKS signature verification (RS256).
- JWT expiry and issuer validation.
- Optional audience and authorized-party validation.
- Clerk organization administrator role detection.
- Server-side administrator allowlist.
- School organization administrator authorization.
"""

from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from jwt import PyJWKClient

from config import settings


# ---------------------------------------------------------
# SWAGGER / BEARER AUTHENTICATION
# ---------------------------------------------------------

bearer_scheme = HTTPBearer(auto_error=False)

_jwk_client: Optional[PyJWKClient] = None


# ---------------------------------------------------------
# CLERK JWKS
# ---------------------------------------------------------

def _get_jwk_client() -> PyJWKClient:
    global _jwk_client

    if _jwk_client is None:
        if not settings.CLERK_JWKS_URL:
            raise HTTPException(
                status_code=500,
                detail="Server authentication is not configured.",
            )

        _jwk_client = PyJWKClient(
            settings.CLERK_JWKS_URL,
            cache_keys=True,
        )

    return _jwk_client


def _signing_key_for(token: str):
    """Retrieve the signing key from Clerk JWKS."""

    try:
        return (
            _get_jwk_client()
            .get_signing_key_from_jwt(token)
            .key
        )
    except jwt.PyJWKClientError:
        raise HTTPException(
            status_code=401,
            detail="Could not resolve the Clerk signing key.",
        )


# ---------------------------------------------------------
# AUTHENTICATED USER
# ---------------------------------------------------------

@dataclass
class AuthUser:
    id: str
    role: str
    claims: dict

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


# ---------------------------------------------------------
# SAFE ROLE EXTRACTION
# ---------------------------------------------------------

def _role_from_claims(user_id: str, claims: dict) -> str:
    """Determine the user's role from verified Clerk claims."""

    # 1. Server-controlled administrator allowlist.
    admin_user_ids = settings.ADMIN_USER_IDS or []

    if user_id in admin_user_ids:
        return "admin"

    # 2. Clerk organization administrator role.
    organization = claims.get("o") or {}

    if isinstance(organization, dict):
        organization_role = organization.get("rol")

        if organization_role in ("admin", "org:admin"):
            return "admin"

    # 3. Top-level role claim.
    claimed_role = claims.get("role")

    if claimed_role in ("admin", "org:admin"):
        return "admin"

    # 4. Clerk public metadata.
    public_metadata = claims.get("public_metadata") or {}

    if isinstance(public_metadata, dict):
        if public_metadata.get("role") == "admin":
            return "admin"

    # 5. Custom session metadata.
    # Use only claims configured by a trusted Clerk session-token template.
    metadata = claims.get("metadata") or {}

    if isinstance(metadata, dict):
        if metadata.get("role") == "admin":
            return "admin"

    return "user"


# ---------------------------------------------------------
# TOKEN VERIFICATION
# ---------------------------------------------------------

def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        bearer_scheme
    ),
) -> AuthUser:
    """Verify the Clerk JWT and return the authenticated user."""

    # 1. Get bearer token.
    token = None

    if credentials is not None:
        if credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=401,
                detail="Bearer authentication is required.",
            )

        token = credentials.credentials

    # Fallback for direct Request-header usage.
    if not token:
        header = request.headers.get("Authorization", "")
        scheme, _, header_token = header.partition(" ")

        if scheme.lower() == "bearer" and header_token.strip():
            token = header_token.strip()

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token.",
        )

    # 2. Check Clerk configuration.
    if not settings.CLERK_ISSUER:
        raise HTTPException(
            status_code=500,
            detail="Server authentication is not configured.",
        )

    # 3. Retrieve signing key.
    key = _signing_key_for(token)

    # 4. JWT verification options.
    options = {
        "require": ["exp", "sub", "iss"],
        "verify_aud": bool(settings.CLERK_AUDIENCE),
    }

    # 5. Verify JWT signature and claims.
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=settings.CLERK_ISSUER,
            audience=settings.CLERK_AUDIENCE or None,
            options=options,
            leeway=10,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="Token expired. Please sign in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid Clerk token.",
        )

    # 6. Validate authorized party.
    parties = settings.CLERK_AUTHORIZED_PARTIES or []

    if parties:
        authorized_party = claims.get("azp")

        if authorized_party not in parties:
            raise HTTPException(
                status_code=401,
                detail="Token authorized party not allowed.",
            )

    # 7. Get verified user ID.
    user_id = claims.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="User identity missing from Clerk token.",
        )

    # 8. Resolve user role.
    user_role = _role_from_claims(
        user_id=user_id,
        claims=claims,
    )

    return AuthUser(
        id=user_id,
        role=user_role,
        claims=claims,
    )


# ---------------------------------------------------------
# GENERAL ADMINISTRATOR AUTHORIZATION
# ---------------------------------------------------------

def require_admin(
    user: AuthUser = Depends(get_current_user),
) -> AuthUser:
    """Require the application's administrator role."""

    if not user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Administrator role required.",
        )

    return user


# ---------------------------------------------------------
# SCHOOL ORGANIZATION ADMINISTRATOR AUTHORIZATION
# ---------------------------------------------------------

def require_school_admin(
    user: AuthUser = Depends(get_current_user),
) -> AuthUser:
    """Require an administrator of the configured school organization.

    The organization ID and role are read only from the verified
    Clerk session-token claims. A server-side allowlist alone cannot
    bypass the organization membership and organization-role checks.
    """

    expected_organization_id = settings.CLERK_ORGANIZATION_ID

    # Fail closed if the school organization is not configured.
    if not expected_organization_id:
        raise HTTPException(
            status_code=503,
            detail=(
                "School organization authentication "
                "is not configured."
            ),
        )

    organization = user.claims.get("o")

    if not isinstance(organization, dict):
        raise HTTPException(
            status_code=403,
            detail="School organization membership is required.",
        )

    organization_id = organization.get("id")
    organization_role = organization.get("rol")

    # Require membership in the exact configured Clerk organization.
    if organization_id != expected_organization_id:
        raise HTTPException(
            status_code=403,
            detail="Access to this school organization is denied.",
        )

    # Require an administrator role within that organization.
    if organization_role not in ("admin", "org:admin"):
        raise HTTPException(
            status_code=403,
            detail=(
                "School organization administrator "
                "role required."
            ),
        )

    # Preserve the application's existing administrator role check.
    if not user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Administrator role required.",
        )

    return user
