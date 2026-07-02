"""Security utilities for CounselBridge.

Provides password hashing via bcrypt, JWT token management,
OAuth2 scheme configuration, and role-based access control.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional, Union
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.database import get_db
from src.models.user import User

logger = logging.getLogger(__name__)

# Password hashing context using bcrypt
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12,
)

# OAuth2 scheme for token extraction from requests
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login",
    auto_error=True,
)


class TokenType(str, Enum):
    """JWT token type enumeration."""

    ACCESS = "access"
    REFRESH = "refresh"


class TokenPayload(BaseModel):
    """Decoded JWT token payload structure."""

    sub: str  # User ID (UUID as string)
    org_id: Optional[str] = None  # Organization ID
    type: TokenType = TokenType.ACCESS
    roles: list[str] = []
    iat: datetime
    exp: datetime


class TokenResponse(BaseModel):
    """Token response returned to clients on authentication."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt.

    Args:
        plain_password: The user's plain-text password.

    Returns:
        A bcrypt hash string suitable for storage.
    """
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a bcrypt hash.

    Args:
        plain_password: The password to verify.
        hashed_password: The stored bcrypt hash.

    Returns:
        True if the password matches, False otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


# ---------------------------------------------------------------------------
# JWT tokens
# ---------------------------------------------------------------------------


def create_access_token(
    user_id: Union[str, UUID],
    org_id: Optional[Union[str, UUID]] = None,
    roles: Optional[list[str]] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a JWT access token for an authenticated user.

    Args:
        user_id: The user's UUID.
        org_id: The user's organization UUID (for tenant isolation).
        roles: List of role names assigned to the user.
        expires_delta: Custom expiration time. Defaults to JWT_EXPIRATION_HOURS.

    Returns:
        An encoded JWT string.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)

    if expires_delta is None:
        expires_delta = timedelta(hours=settings.JWT_EXPIRATION_HOURS)

    payload = {
        "sub": str(user_id),
        "org_id": str(org_id) if org_id else None,
        "type": TokenType.ACCESS.value,
        "roles": roles or [],
        "iat": now,
        "exp": now + expires_delta,
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    return token


def create_refresh_token(
    user_id: Union[str, UUID],
    org_id: Optional[Union[str, UUID]] = None,
) -> str:
    """Create a JWT refresh token with extended expiration.

    Args:
        user_id: The user's UUID.
        org_id: The user's organization UUID.

    Returns:
        An encoded JWT refresh token string.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(hours=settings.JWT_REFRESH_EXPIRATION_HOURS)

    payload = {
        "sub": str(user_id),
        "org_id": str(org_id) if org_id else None,
        "type": TokenType.REFRESH.value,
        "iat": now,
        "exp": now + expires_delta,
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    return token


def create_token_pair(
    user_id: Union[str, UUID],
    org_id: Optional[Union[str, UUID]] = None,
    roles: Optional[list[str]] = None,
) -> TokenResponse:
    """Create both access and refresh tokens for a user.

    Args:
        user_id: The user's UUID.
        org_id: The user's organization UUID.
        roles: List of role names assigned to the user.

    Returns:
        A TokenResponse containing both tokens and metadata.
    """
    settings = get_settings()
    access_token = create_access_token(user_id, org_id, roles)
    refresh_token = create_refresh_token(user_id, org_id)
    expires_in = int(timedelta(hours=settings.JWT_EXPIRATION_HOURS).total_seconds())

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    )


def decode_token(token: str) -> TokenPayload:
    """Decode and validate a JWT token.

    Args:
        token: The encoded JWT string.

    Returns:
        A TokenPayload with the decoded claims.

    Raises:
        HTTPException: If the token is invalid or expired.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )

        # Validate required claims
        if "sub" not in payload or "exp" not in payload:
            raise JWTError("Missing required claims")

        return TokenPayload(
            sub=payload["sub"],
            org_id=payload.get("org_id"),
            type=TokenType(payload.get("type", TokenType.ACCESS.value)),
            roles=payload.get("roles", []),
            iat=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
            exp=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(exc)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency to extract and validate the current user.

    Usage:
        @router.get("/profile")
        async def profile(user: User = Depends(get_current_user)):
            ...

    Args:
        token: The JWT extracted from the Authorization header.
        db: The database session.

    Returns:
        The fully loaded User model instance.

    Raises:
        HTTPException: 401 if token is invalid or user not found.
    """
    token_payload = decode_token(token)

    if token_payload.type != TokenType.ACCESS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = UUID(token_payload.sub)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Set tenant context for downstream use
    from src.core.database import set_tenant

    if user.org_id:
        set_tenant(user.org_id)

    return user


async def get_current_active_user(
    user: User = Depends(get_current_user),
) -> User:
    """Dependency that ensures the user is active (not suspended).

    Raises:
        HTTPException: 403 if user account is suspended.
    """
    if user.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is suspended",
        )
    return user


def require_role(*required_roles: str):
    """Create a dependency that checks for specific role membership.

    Usage:
        @router.delete("/admin/users/{id}")
        async def delete_user(
            user: User = Depends(require_role("admin", "super_admin")),
        ):
            ...

    Args:
        required_roles: One or more role names the user must have.

    Returns:
        A FastAPI dependency callable.
    """

    async def role_checker(
        token: str = Depends(oauth2_scheme),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        user = await get_current_user(token, db)

        # Build effective role set from user roles
        user_role_names = {role.name for role in user.roles}

        # Check if user has any of the required roles
        if not any(role in user_role_names for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {', '.join(required_roles)}",
            )
        return user

    return role_checker


def require_permission(*required_permissions: str):
    """Create a dependency that checks for specific permissions.

    Usage:
        @router.post("/documents")
        async def create_doc(
            user: User = Depends(require_permission("documents.create")),
        ):
            ...

    Args:
        required_permissions: One or more permission codenames.

    Returns:
        A FastAPI dependency callable.
    """

    async def permission_checker(
        token: str = Depends(oauth2_scheme),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        user = await get_current_user(token, db)

        # Build effective permission set from all roles
        user_permissions = set()
        for role in user.roles:
            for perm in role.permissions:
                user_permissions.add(perm.codename)

        if not all(perm in user_permissions for perm in required_permissions):
            missing = [p for p in required_permissions if p not in user_permissions]
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permissions: {', '.join(missing)}",
            )
        return user

    return permission_checker
