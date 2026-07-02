"""
CounselBridge API Dependencies

Shared FastAPI dependencies for database sessions, authentication,
permission enforcement, tenant isolation, and organization context.
"""

from __future__ import annotations

import logging
from typing import AsyncGenerator, Callable, List, Optional

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.db.session import AsyncSessionLocal
from counselbridge.core.config import settings
from counselbridge.core.exceptions import AuthenticationError, AuthorizationError
from counselbridge.models.user import User, UserRole
from counselbridge.models.organization import Organization

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Tenant Context
# ---------------------------------------------------------------------------

class TenantContext(BaseModel):
    """Context object carrying tenant/organization scope for a request."""

    org_id: Optional[str] = None
    org_slug: Optional[str] = None
    client_id: Optional[str] = None
    matter_id: Optional[str] = None

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session; rollback on error, always close."""
    session: AsyncSession = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

class TokenPayload(BaseModel):
    """Validated JWT token payload."""

    sub: str          # user id
    email: str
    org_id: Optional[str] = None
    roles: List[str] = []
    exp: Optional[int] = None
    iat: Optional[int] = None
    jti: Optional[str] = None  # token unique id for revocation


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Validate the Bearer JWT and return the corresponding User row.

    Raises:
        AuthenticationError: If the token is missing, expired, or invalid.
    """
    if credentials is None:
        raise AuthenticationError("Authentication required: Bearer token missing")

    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        token_data = TokenPayload(**payload)
    except JWTError as exc:
        raise AuthenticationError(f"Invalid token: {exc}") from exc

    # Check token blacklist (revoked tokens)
    is_revoked = await _is_token_revoked(db, token_data.jti)
    if is_revoked:
        raise AuthenticationError("Token has been revoked")

    user = await db.get(User, token_data.sub)
    if user is None or user.deleted_at is not None:
        raise AuthenticationError("User not found or deactivated")

    if not user.is_active:
        raise AuthenticationError("User account is deactivated")

    # Attach token payload to user for downstream use
    user._token_payload = token_data  # type: ignore[attr-defined]
    return user


async def _is_token_revoked(db: AsyncSession, jti: Optional[str]) -> bool:
    """Check if a token JTI is in the revocation list."""
    if jti is None:
        return False
    # In production this checks Redis / cache; placeholder here
    # from counselbridge.cache import redis_client
    # return await redis_client.sismember("token_blacklist", jti)
    return False  # TODO: wire up Redis-backed revocation


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Dependency wrapper ensuring the user is active."""
    if not current_user.is_active:
        raise AuthenticationError("Inactive user")
    return current_user


# ---------------------------------------------------------------------------
# Permissions / RBAC
# ---------------------------------------------------------------------------

class PermissionChecker:
    """Callable dependency that enforces role-based access control."""

    def __init__(self, allowed_roles: List[UserRole]) -> None:
        self.allowed_roles = allowed_roles

    async def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        user_roles = set(current_user.roles or [])
        allowed = {r.value if hasattr(r, "value") else r for r in self.allowed_roles}
        if not user_roles.intersection(allowed):
            logger.warning(
                "User %s (roles=%s) denied access; required=%s",
                current_user.id,
                user_roles,
                allowed,
            )
            raise AuthorizationError(
                f"Insufficient permissions. Required one of: {allowed}"
            )
        return current_user


def require_permissions(*roles: UserRole) -> Callable:
    """
    Factory: produce a Depends-ready callable that enforces *roles*.

    Usage:
        @router.get("/admin-only", dependencies=[Depends(require_permissions(UserRole.ADMIN))])
    """
    return Depends(PermissionChecker(list(roles)))


def require_admin() -> Callable:
    """Shorthand for admin-only endpoints."""
    return require_permissions(UserRole.ADMIN, UserRole.SUPERADMIN)


def require_attorney_or_above() -> Callable:
    """Shorthand for attorney, admin, or superadmin."""
    return require_permissions(
        UserRole.ATTORNEY, UserRole.ADMIN, UserRole.SUPERADMIN
    )


# ---------------------------------------------------------------------------
# Tenant Isolation
# ---------------------------------------------------------------------------

async def get_tenant_context(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> TenantContext:
    """
    Build tenant context from the authenticated user + optional query headers.

    The context ensures all downstream queries are scoped to the user's
    organization and optionally a specific client/matter.
    """
    token_payload: Optional[TokenPayload] = getattr(
        current_user, "_token_payload", None
    )
    org_id = token_payload.org_id if token_payload else current_user.org_id

    # Allow explicit client/matter overrides via query params
    client_id = request.query_params.get("client_id")
    matter_id = request.query_params.get("matter_id")

    ctx = TenantContext(
        org_id=org_id,
        org_slug=None,  # populated below if org exists
        client_id=client_id,
        matter_id=matter_id,
    )

    # Resolve org slug for logging/auditing
    if org_id:
        org = await request.state.db.get(Organization, org_id) if hasattr(request.state, "db") else None
        if org:
            ctx.org_slug = org.slug

    # Attach to request.state for access in endpoint bodies
    request.state.tenant = ctx
    return ctx


async def enforce_tenant_isolation(
    tenant: TenantContext = Depends(get_tenant_context),
) -> TenantContext:
    """
    Hard dependency: reject requests that don't carry an org context.
    Use on endpoints that absolutely require multi-tenant isolation.
    """
    if tenant.org_id is None:
        raise AuthorizationError(
            "Tenant isolation required: no organization context"
        )
    return tenant


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

async def get_current_org(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Optional[Organization]:
    """
    Return the Organization row for the currently authenticated user.

    Returns None for platform-level superadmins without an org.
    """
    token_payload: Optional[TokenPayload] = getattr(
        current_user, "_token_payload", None
    )
    org_id = token_payload.org_id if token_payload else current_user.org_id

    if org_id is None:
        return None

    org = await db.get(Organization, org_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found or deactivated",
        )
    return org


# ---------------------------------------------------------------------------
# Pagination helpers
# ---------------------------------------------------------------------------

def get_pagination_params(
    skip: int = 0,
    limit: int = 100,
) -> dict:
    """Parse common pagination query params; clamp limit to safe bounds."""
    limit = min(max(limit, 1), 500)
    skip = max(skip, 0)
    return {"skip": skip, "limit": limit}


PaginationDep = Depends(get_pagination_params)
