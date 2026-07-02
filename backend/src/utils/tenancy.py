"""Tenant isolation utilities for CounselBridge.

Provides middleware, context management, and query filtering
to ensure strict multi-tenant data isolation at the database level.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Coroutine, Optional
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy import Select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_tenant, reset_tenant, set_tenant

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tenant context middleware
# ---------------------------------------------------------------------------


class TenantMiddleware:
    """FastAPI middleware to extract and set tenant context from requests.

    The tenant is identified from the JWT token's org_id claim.
    All downstream database queries are automatically scoped
    to this tenant.

    Usage:
        app.add_middleware(TenantMiddleware)
    """

    async def __call__(
        self,
        request: Request,
        call_next: Callable[[Request], Coroutine[Any, Any, Any]],
    ) -> Any:
        """Process the request with tenant context.

        Extracts the org_id from the JWT token (if present) and sets
        it in the async context for downstream use.
        """
        tenant_token = None
        try:
            # Extract org_id from JWT token if Authorization header is present
            auth_header = request.headers.get("authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                from jose import jwt

                from src.core.config import get_settings

                settings = get_settings()
                try:
                    payload = jwt.decode(
                        token,
                        settings.JWT_SECRET,
                        algorithms=[settings.JWT_ALGORITHM],
                    )
                    org_id_str = payload.get("org_id")
                    if org_id_str:
                        org_id = UUID(org_id_str)
                        tenant_token = set_tenant(org_id)
                        logger.debug("Tenant set from JWT: %s", org_id)
                except Exception:
                    # Invalid token - let endpoint handlers deal with auth
                    pass

            response = await call_next(request)
            return response
        finally:
            if tenant_token is not None:
                reset_tenant(tenant_token)


# ---------------------------------------------------------------------------
# Tenant query filtering
# ---------------------------------------------------------------------------


def apply_tenant_filter(
    stmt: Select,
    tenant_column: Any,
    tenant_id: Optional[UUID] = None,
) -> Select:
    """Apply a tenant filter to a SQLAlchemy select statement.

    If tenant_id is not provided, uses the current context tenant.

    Args:
        stmt: The SQLAlchemy select statement to filter.
        tenant_column: The column object representing the tenant FK.
        tenant_id: Explicit tenant ID (uses context if None).

    Returns:
        The filtered select statement.
    """
    effective_tenant = tenant_id or get_tenant()
    if effective_tenant is None:
        raise TenantNotSetError("No tenant context available for query filtering")
    return stmt.where(tenant_column == effective_tenant)


def build_tenant_condition(
    tenant_column: Any,
    tenant_id: Optional[UUID] = None,
) -> Any:
    """Build a SQLAlchemy where clause for tenant filtering.

    Args:
        tenant_column: The column object representing the tenant FK.
        tenant_id: Explicit tenant ID (uses context if None).

    Returns:
        A SQLAlchemy binary expression for tenant equality.
    """
    effective_tenant = tenant_id or get_tenant()
    if effective_tenant is None:
        raise TenantNotSetError("No tenant context available")
    return tenant_column == effective_tenant


# ---------------------------------------------------------------------------
# Tenant-scoped query helper
# ---------------------------------------------------------------------------


class TenantScopedQuery:
    """Helper class for building tenant-scoped database queries.

    Usage:
        query = TenantScopedQuery(db, MyModel)
        results = await query.all()
        result = await query.get_by_id(some_id)
        result = await query.filter(MyModel.status == "active")
    """

    def __init__(
        self,
        db: AsyncSession,
        model: Any,
        tenant_id: Optional[UUID] = None,
    ) -> None:
        """Initialize a tenant-scoped query builder.

        Args:
            db: The async database session.
            model: The SQLAlchemy model class to query.
            tenant_id: Explicit tenant ID (uses context if None).
        """
        self.db = db
        self.model = model
        self.tenant_id = tenant_id or get_tenant()
        if self.tenant_id is None:
            raise TenantNotSetError(
                f"No tenant context for querying {model.__name__}"
            )

    def _base_query(self) -> Select:
        """Return a select statement filtered by tenant."""
        return select(self.model).where(
            self.model.org_id == self.tenant_id
        )

    async def all(self) -> list[Any]:
        """Return all records for the current tenant."""
        from sqlalchemy import select
        result = await self.db.execute(
            select(self.model).where(self.model.org_id == self.tenant_id)
        )
        return list(result.scalars().all())

    async def get_by_id(self, record_id: UUID) -> Optional[Any]:
        """Get a record by ID, scoped to the current tenant.

        Args:
            record_id: The UUID of the record to retrieve.

        Returns:
            The model instance if found, None otherwise.
        """
        from sqlalchemy import select
        result = await self.db.execute(
            select(self.model)
            .where(self.model.org_id == self.tenant_id)
            .where(self.model.id == record_id)
        )
        return result.scalar_one_or_none()

    async def filter(self, *criteria: Any) -> list[Any]:
        """Filter records by additional criteria within the tenant.

        Args:
            criteria: Additional SQLAlchemy filter expressions.

        Returns:
            List of matching model instances.
        """
        from sqlalchemy import select
        stmt = (
            select(self.model)
            .where(self.model.org_id == self.tenant_id)
            .where(and_(*criteria))
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class TenantNotSetError(Exception):
    """Raised when a tenant context is required but not available."""

    pass


class TenantAccessDeniedError(HTTPException):
    """Raised when a user attempts to access a different tenant's data."""

    def __init__(self, detail: str = "Access denied for this tenant") -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )


# ---------------------------------------------------------------------------
# Dependency for FastAPI
# ---------------------------------------------------------------------------


async def require_tenant(request: Request) -> UUID:
    """FastAPI dependency to extract the tenant from the request.

    Usage:
        @router.get("/items")
        async def list_items(tenant_id: UUID = Depends(require_tenant)):
            ...

    Args:
        request: The FastAPI request object.

    Returns:
        The organization UUID extracted from the JWT token.

    Raises:
        HTTPException: 401 if no valid tenant in token.
    """
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header[7:]
    from jose import jwt

    from src.core.config import get_settings

    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        org_id_str = payload.get("org_id")
        if not org_id_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No organization context in token",
            )
        return UUID(org_id_str)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(exc)}",
        )


def with_tenant_scope(tenant_id: UUID) -> Any:
    """Context manager for executing code within a tenant scope.

    Usage:
        async with with_tenant_scope(org_id) as tenant_id:
            # All queries here are tenant-scoped
            results = await db.execute(select(MyModel))

    Args:
        tenant_id: The organization UUID to set as context.

    Yields:
        The tenant_id for confirmation.
    """
    import contextlib

    @contextlib.asynccontextmanager
    async def _scope():
        token = set_tenant(tenant_id)
        try:
            yield tenant_id
        finally:
            reset_tenant(token)

    return _scope()
