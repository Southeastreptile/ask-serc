"""Request authentication for Ask SERC.

Every request must arrive through Cloudflare Access. Access signs each request
with a JWT in the `Cf-Access-Jwt-Assertion` header. We verify that JWT here, so
calling the Cloud Run URL directly (bypassing Cloudflare) gets a 401.

Config (Secret Manager / env, never committed):
  CF_ACCESS_TEAM_DOMAIN  e.g. https://<team>.cloudflareaccess.com
  CF_ACCESS_AUD          Application Audience (AUD) tag of the Access app
  ADMIN_EMAILS           comma-separated emails allowed to use admin endpoints

Local development only: ASK_SERC_DEV_AUTH_EMAIL=<email> skips JWT checks and
treats every request as that user. It is refused on Cloud Run (K_SERVICE set).
"""

import logging
import os
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request

logger = logging.getLogger(__name__)

_TEAM_DOMAIN = os.environ.get("CF_ACCESS_TEAM_DOMAIN", "").rstrip("/")
_AUD = os.environ.get("CF_ACCESS_AUD", "")
_ADMINS = {
    e.strip().lower()
    for e in os.environ.get("ADMIN_EMAILS", "").split(",")
    if e.strip()
}
_DEV_EMAIL = os.environ.get("ASK_SERC_DEV_AUTH_EMAIL", "").strip().lower()

if _DEV_EMAIL and os.environ.get("K_SERVICE"):
    raise RuntimeError("ASK_SERC_DEV_AUTH_EMAIL must never be set on Cloud Run")

_jwks: jwt.PyJWKClient | None = None


def _jwks_client() -> jwt.PyJWKClient:
    global _jwks
    if _jwks is None:
        _jwks = jwt.PyJWKClient(f"{_TEAM_DOMAIN}/cdn-cgi/access/certs", cache_keys=True)
    return _jwks


@dataclass(frozen=True)
class User:
    email: str

    @property
    def is_admin(self) -> bool:
        return self.email in _ADMINS


def require_user(request: Request) -> User:
    """FastAPI dependency: verified Cloudflare Access user, or 401. Fails closed."""
    if _DEV_EMAIL:
        return User(email=_DEV_EMAIL)

    if not (_TEAM_DOMAIN and _AUD):
        logger.error("CF_ACCESS_TEAM_DOMAIN / CF_ACCESS_AUD not configured; rejecting request")
        raise HTTPException(status_code=503, detail="Authentication not configured")

    token = request.headers.get("Cf-Access-Jwt-Assertion")
    if not token:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=_AUD,
            issuer=_TEAM_DOMAIN,
            options={"require": ["exp", "iat", "aud", "iss"]},
        )
    except Exception as exc:  # noqa: BLE001 - any failure is a 401
        logger.warning(f"Rejected Access JWT: {type(exc).__name__}")
        raise HTTPException(status_code=401, detail="Unauthorized") from None

    email = (claims.get("email") or "").strip().lower()
    if not email:
        # Service tokens have no email; Ask SERC is for people only.
        raise HTTPException(status_code=403, detail="Forbidden")
    return User(email=email)


def require_admin(user: User = Depends(require_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Forbidden")
    return user
