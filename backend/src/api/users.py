"""
CounselBridge User Management Endpoints

CRUD operations for user accounts, plus role assignment.
All endpoints enforce RBAC and tenant isolation.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.exceptions import AuthorizationError, NotFoundError, ConflictError
from counselbridge.models.user import User, UserRole

from .deps import (
    get_db,
    get_current_user,
    require_permissions,
    require_admin,
    get_pagination_params,
    PaginationDep,
)
from .schemas import (
    UserCreate,
    UserUpdate,
    UserResponse,
    UserRoleAssignment,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


# ---------------------------------------------------------------------------
# Helper: enforce users can only manage users in their own org
# ---------------------------------------------------------------------------

def _ensure_same_org(current: User, target: Optional[User] = None) -> None:
    """Raise if *current* is not allowed to act across org boundaries."""
    if current.is_superadmin:
        return
    if target is not None and str(target.org_id) != str(current.org_id):
        raise AuthorizationError("Cannot manage users outside your organization")


# ---------------------------------------------------------------------------
# GET /api/v1/users
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=PaginatedResponse,
    dependencies=[require_permissions(UserRole.ADMIN, UserRole.SUPERADMIN)],
    summary="List users (paginated)",
)
async def list_users(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    role: Optional[UserRole] = Query(None, description="Filter by role"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    search: Optional[str] = Query(None, description="Search name or email"),
) -> PaginatedResponse:
    """
    List all users within the current user's organization.

    Superadmins can list across all organizations.
    Supports filtering by role, active status, and text search.
    """
    stmt = select(User).where(User.deleted_at.is_(None))

    # Tenant isolation
    if not current_user.is_superadmin:
        stmt = stmt.where(User.org_id == current_user.org_id)

    # Filters
    if role:
        # Postgres array containment check
        stmt = stmt.where(User.roles.contains([role.value]))
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            (User.email.ilike(pattern))
            | (User.first_name.ilike(pattern))
            | (User.last_name.ilike(pattern))
        )

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_result = await db.execute(count_stmt)
    total: int = total_result.scalar() or 0

    # Paginate
    stmt = (
        stmt.order_by(User.created_at.desc())
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    users = result.scalars().all()

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[UserResponse.model_validate(u) for u in users],
    )


# ---------------------------------------------------------------------------
# POST /api/v1/users
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require_permissions(UserRole.ADMIN, UserRole.SUPERADMIN)],
    summary="Create a new user",
)
async def create_user(
    req: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Create a new user account. Admins can only create users in their own org.
    """
    # Duplicate check
    existing = await db.execute(
        select(User).where(User.email == req.email, User.deleted_at.is_(None))
    )
    if existing.scalar_one_or_none():
        raise ConflictError(f"User with email '{req.email}' already exists")

    from counselbridge.api.auth import pwd_context

    # Resolve org_id
    org_id = req.org_id or current_user.org_id
    if not current_user.is_superadmin and org_id != str(current_user.org_id):
        raise AuthorizationError("Cannot create user in a different organization")

    user = User(
        email=req.email,
        first_name=req.first_name,
        last_name=req.last_name,
        password_hash=pwd_context.hash(req.password),
        roles=[req.role.value],
        org_id=org_id,
        is_active=req.is_active,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    logger.info("User %s created by %s", user.id, current_user.id)
    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# GET /api/v1/users/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get a user by ID",
)
async def get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Retrieve a single user by ID. Users can view themselves; admins can view org users."""
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("User not found")

    if str(user.id) != str(current_user.id):
        _ensure_same_org(current_user, user)

    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# PUT /api/v1/users/{id}
# ---------------------------------------------------------------------------

@router.put(
    "/{user_id}",
    response_model=UserResponse,
    summary="Update a user",
)
async def update_user(
    user_id: str,
    req: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Update user fields. Users can update their own profile;
    admins can update any user in their org; superadmins can update anyone.
    """
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("User not found")

    # Authorization: self or admin/superadmin
    is_self = str(user.id) == str(current_user.id)
    is_admin = current_user.is_admin or current_user.is_superadmin
    if not is_self and not is_admin:
        raise AuthorizationError("Cannot update another user's profile")
    if not is_self:
        _ensure_same_org(current_user, user)

    # Apply updates
    from counselbridge.api.auth import pwd_context

    if req.email is not None:
        user.email = req.email
    if req.first_name is not None:
        user.first_name = req.first_name
    if req.last_name is not None:
        user.last_name = req.last_name
    if req.password is not None:
        user.password_hash = pwd_context.hash(req.password)
    if req.role is not None:
        # Only admins can change roles
        if not is_admin:
            raise AuthorizationError("Only admins can change user roles")
        user.roles = [req.role.value]
    if req.is_active is not None:
        if not is_admin:
            raise AuthorizationError("Only admins can change active status")
        user.is_active = req.is_active

    user.updated_at = datetime.now(timezone.utc)
    db.add(user)

    logger.info("User %s updated by %s", user.id, current_user.id)
    return UserResponse.model_validate(user)


# ---------------------------------------------------------------------------
# DELETE /api/v1/users/{id} — soft delete
# ---------------------------------------------------------------------------

@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a user",
)
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """
    Soft-delete a user account. Admins can delete users in their org;
    superadmins can delete anyone. Self-deletion is allowed.
    """
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("User not found")

    is_self = str(user.id) == str(current_user.id)
    is_admin = current_user.is_admin or current_user.is_superadmin
    if not is_self and not is_admin:
        raise AuthorizationError("Cannot delete another user")
    if not is_self:
        _ensure_same_org(current_user, user)

    user.deleted_at = datetime.now(timezone.utc)
    user.is_active = False
    db.add(user)

    logger.info("User %s soft-deleted by %s", user.id, current_user.id)


# ---------------------------------------------------------------------------
# PUT /api/v1/users/{id}/roles
# ---------------------------------------------------------------------------

@router.put(
    "/{user_id}/roles",
    response_model=UserResponse,
    dependencies=[require_permissions(UserRole.ADMIN, UserRole.SUPERADMIN)],
    summary="Assign roles to a user",
)
async def assign_roles(
    user_id: str,
    req: UserRoleAssignment,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Assign one or more roles to a user. Replaces existing roles.
    Admins can only assign roles within their organization.
    """
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("User not found")

    _ensure_same_org(current_user, user)

    # Prevent non-superadmin from assigning superadmin
    if UserRole.SUPERADMIN in req.roles and not current_user.is_superadmin:
        raise AuthorizationError("Only superadmins can assign the superadmin role")

    user.roles = [r.value for r in req.roles]
    user.updated_at = datetime.now(timezone.utc)
    db.add(user)

    logger.info("Roles updated for user %s by %s: %s", user.id, current_user.id, user.roles)
    return UserResponse.model_validate(user)
