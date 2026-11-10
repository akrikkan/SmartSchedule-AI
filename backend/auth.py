"""Clerk session-token verification and role handling.

The frontend already sends `Authorization: Bearer <Clerk session JWT>`. Until now the
backend ignored it. Here the signature (RS256 via Clerk's JWKS), expiry, issuer and
(optionally) authorized party are verified.
"""
from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
from jwt import PyJWKClient

from config import settings

_jwk_client: Optional[PyJWKClient] = None


def _get_jwk_client() -> PyJWKClient:
    global _jwk_client
    if _jwk_client is None:
        if not settings.CLERK_JWKS_URL:
            raise HTTPException(status_code=500, detail="Server auth is not configured (CLERK_JWKS_URL missing).")
        _jwk_client = PyJWKClient(settings.CLERK_JWKS_URL, cache_keys=True)
    return _jwk_client


def _signing_key_for(token: str):
    """Isolated so tests can substitute a local key."""
    try:
        return _get_jwk_client().get_signing_key_from_jwt(token).key
    except jwt.PyJWKClientError as e:
        raise HTTPException(status_code=401, detail=f"Could not resolve signing key: {e}")


@dataclass
class AuthUser:
    id: str
    role: str  # "admin" | "user"
    claims: dict

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _role_from_claims(user_id: str, claims: dict) -> str:
    if user_id in settings.ADMIN_USER_IDS:
        return "admin"
    claimed = claims.get("role") or (claims.get("metadata") or {}).get("role") \
        or (claims.get("public_metadata") or {}).get("role")
    return "admin" if claimed == "admin" else "user"


def get_current_user(request: Request) -> AuthUser:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    if not settings.CLERK_ISSUER:
        raise HTTPException(status_code=500, detail="Server auth is not configured (CLERK_ISSUER missing).")

    key = _signing_key_for(token)
    options = {"require": ["exp", "sub", "iss"], "verify_aud": bool(settings.CLERK_AUDIENCE)}
    try:
        claims = jwt.decode(
            token, key, algorithms=["RS256"], issuer=settings.CLERK_ISSUER,
            audience=settings.CLERK_AUDIENCE or None, options=options, leeway=10,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired.")
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")

    parties = settings.CLERK_AUTHORIZED_PARTIES
    if parties and claims.get("azp") not in parties:
        raise HTTPException(status_code=401, detail="Token authorized party not allowed.")

    return AuthUser(id=claims["sub"], role=_role_from_claims(claims["sub"], claims), claims=claims)


def require_admin(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator role required.")
    return user
