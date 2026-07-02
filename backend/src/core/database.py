"""Async database layer for CounselBridge.

Provides PostgreSQL async engine, session management,
tenant context propagation, and pgvector integration.
"""

from __future__ import annotations

import contextvars
import logging
from typing import AsyncGenerator, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

from src.core.config import get_settings

logger = logging.getLogger(__name__)

# Tenant context stored in a context variable for request-scoped isolation
_tenant_context: contextvars.ContextVar[Optional[UUID]] = contextvars.ContextVar(
    "tenant_context", default=None
)

# SQLAlchemy declarative base - all models inherit from this
Base = declarative_base()

# Engine and session factory - initialized on first use
_engine: Optional[AsyncEngine] = None
_async_session_maker: Optional[async_sessionmaker[AsyncSession]] = None


def get_engine() -> AsyncEngine:
    """Return the global async SQLAlchemy engine, creating it if needed.

    The engine is created with connection pooling optimized for async
    PostgreSQL workloads. pgvector extension is registered on connect.
    """
    global _engine
    if _engine is None:
        settings = get_settings()
        if settings.ENV == "testing":
            # Use NullPool in testing to avoid connection pool issues
            _engine = create_async_engine(
                settings.async_database_url,
                poolclass=NullPool,
                future=True,
                echo=settings.DEBUG,
            )
        else:
            _engine = create_async_engine(
                settings.async_database_url,
                pool_size=settings.DATABASE_POOL_SIZE,
                max_overflow=settings.DATABASE_MAX_OVERFLOW,
                pool_timeout=settings.DATABASE_POOL_TIMEOUT,
                pool_recycle=settings.DATABASE_POOL_RECYCLE,
                future=True,
                echo=settings.DEBUG,
            )
        logger.info("Database engine created for %s", settings.APP_NAME)
    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Return the global async session factory."""
    global _async_session_maker
    if _async_session_maker is None:
        _async_session_maker = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _async_session_maker


def set_tenant(tenant_id: UUID) -> contextvars.Token:
    """Set the current tenant ID in the async context.

    This must be called at the beginning of each request (typically
    in middleware) to ensure all database queries are tenant-scoped.

    Args:
        tenant_id: The organization UUID for the current request.

    Returns:
        A token that can be used to reset the context later.
    """
    return _tenant_context.set(tenant_id)


def get_tenant() -> Optional[UUID]:
    """Get the current tenant ID from the async context.

    Returns None if no tenant has been set for the current context.
    """
    return _tenant_context.get()


def reset_tenant(token: contextvars.Token) -> None:
    """Reset the tenant context using a previously stored token.

    This should be called in a finally block to ensure cleanup.
    """
    _tenant_context.reset(token)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session.

    Usage:
        @router.get("/items")
        async def list_items(db: AsyncSession = Depends(get_db)):
            ...

    The session is automatically committed on success and rolled back
    on exception. The session is closed when the request completes.
    """
    session_maker = get_session_maker()
    async with session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_db_with_tenant(
    tenant_id: UUID,
) -> AsyncGenerator[AsyncSession, None]:
    """Create a database session with tenant context pre-configured.

    This is useful for background tasks and Celery workers where
    FastAPI's dependency injection is not available.

    Args:
        tenant_id: The organization UUID to scope all queries.

    Yields:
        An AsyncSession with tenant context set.
    """
    token = set_tenant(tenant_id)
    try:
        async for session in get_db():
            yield session
    finally:
        reset_tenant(token)


async def init_db() -> None:
    """Initialize database schema and extensions.

    Creates all tables and registers the pgvector extension.
    Should be called during application startup.
    """
    engine = get_engine()
    async with engine.begin() as conn:
        # Enable pgvector extension
        await conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        logger.info("pgvector extension enabled")

    # Import all models to ensure they're registered with Base.metadata
    import src.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created")


async def close_db() -> None:
    """Clean up database resources.

    Disposes the engine and clears connection pools.
    Should be called during application shutdown.
    """
    global _engine, _async_session_maker
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _async_session_maker = None
        logger.info("Database engine disposed")


async def check_db_connection() -> bool:
    """Verify database connectivity with a lightweight query.

    Returns:
        True if the database responds, False otherwise.
    """
    from sqlalchemy import text

    try:
        engine = get_engine()
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            return result.scalar() == 1
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)
        return False
