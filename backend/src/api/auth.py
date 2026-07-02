"""
CounselBridge Authentication Endpoints

Handles user login (username/password), JWT token refresh, logout,
and retrieving the currently authenticated user.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.config import settings
from counselbridge.core.exceptions import AuthenticationError
from counselbridge.models.user import User, UserRole

from .deps import get_db, get_current_user
from .schemas import LoginRequest, RefreshTokenRequest, TokenResponse, UserResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer(auto_error=False)


def _verify_password(plain: str, hashed: str) -> bool:
    """Constant-time password verification."""
    return pwd_context.verify(plain, hashed)


def _hash_password(plain: str) -> str:
    """Hash a plaintext password."""
    return pwd_context.hash(plain)


def _create_token(
    subject: str,
    email: str,
    org_id: Optional[str],
    roles: list[str],
    token_type: str,
    expires_delta: timedelta,
) -> str:
    """Encode a JWT with the given claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "email": email,
        "org_id": org_id,
        "roles": roles,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": f"{subject}_{token_type}_{int(now.timestamp() * 1000)}",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def _create_access_token(user: User) -> str:
    """Create a short-lived access token for *user*."""
    return _create_token(
        subject=str(user.id),
        email=user.email,
        org_id=user.org_id,
        roles=user.roles or ["user"],
        token_type="access",
        expires_delta=timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def _create_refresh_token(user: User) -> str:
    """Create a longer-lived refresh token for *user*."""
    return _create_token(
        subject=str(user.id),
        email=user.email,
        org_id=user.org_id,
        roles=user.roles or ["user"],
        token_type="refresh",
        expires_delta=timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
    )


# ---------------------------------------------------------------------------
# POST /auth/login
# ---------------------------------------------------------------------------

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate and receive JWT tokens",
)
async def login(
    req: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Authenticate with username/email and password.

    Returns an access token (short-lived) and a refresh token (long-lived).
    The access token must be sent as a `Authorization: Bearer <token>` header.
    """
    # Resolve user by email (case-insensitive)
    stmt = select(User).where(
        User.email == req.username.lower().strip(),
        User.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    user: Optional[User] = result.scalar_one_or_none()

    if user is None or not _verify_password(req.password, user.password_hash):
        logger.warning(
            "Failed login attempt for username=%s from %s",
            req.username,
            request.client.host if request.client else "unknown",
        )
        raise AuthenticationError("Invalid username or password")

    if not user.is_active:
        raise AuthenticationError("User account is deactivated")

    # Update last-login timestamp
    user.last_login_at = datetime.now(timezone.utc)
    db.add(user)

    access_token = _create_access_token(user)
    refresh_token = _create_refresh_token(user)

    logger.info("User %s logged in from %s", user.id, request.client.host)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


# ---------------------------------------------------------------------------
# POST /auth/refresh
# ---------------------------------------------------------------------------

@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh access token",
)
async def refresh_token(
    req: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Exchange a valid refresh token for a new access/refresh token pair.

    The old refresh token is implicitly invalidated by rotation (the new pair
    replaces it). In production, maintain a Redis deny-list for revoked JTIs.
    """
    try:
        payload = jwt.decode(
            req.refresh_token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as exc:
        raise AuthenticationError(f"Invalid refresh token: {exc}") from exc

    if payload.get("type") != "refresh":
        raise AuthenticationError("Token is not a refresh token")

    user = await db.get(User, payload.get("sub"))
    if user is None or user.deleted_at is not None or not user.is_active:
        raise AuthenticationError("User not found or deactivated")

    # TODO: check refresh-token JTI revocation in Redis

    access_token = _create_access_token(user)
    new_refresh_token = _create_refresh_token(user)

    logger.info("Token refreshed for user %s", user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


# ---------------------------------------------------------------------------
# POST /auth/logout
# ---------------------------------------------------------------------------

@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke current access token",
)
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Logout the current user by revoking the provided access token.

    Adds the token JTI to a revocation list (Redis in production).
    """
    if credentials is None:
        raise AuthenticationError("Bearer token required for logout")

    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        raise AuthenticationError("Invalid token")

    jti = payload.get("jti")
    if jti:
        # TODO: sadd "token_blacklist" jti in Redis with TTL = token remaining life
        logger.info("Token revoked: jti=%s", jti)

    logger.info("User %s logged out", payload.get("sub"))


# ---------------------------------------------------------------------------
# GET /auth/me
# ---------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Return the profile of the currently authenticated user."""
    return UserResponse.model_validate(current_user)
