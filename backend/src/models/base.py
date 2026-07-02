"""Base SQLAlchemy model with common columns and mixins for CounselBridge.

All models inherit from BaseModel which provides:
- UUID primary key
- Automatic timestamp tracking
- Optional tenant isolation (org_id)
- Optional soft delete support (deleted_at)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import Column, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, declarative_mixin, declared_attr, mapped_column

from src.core.database import Base


# ---------------------------------------------------------------------------
# Base model with common columns
# ---------------------------------------------------------------------------


class BaseModel(Base):
    """Abstract base model providing common columns for all entities.

    Every table in CounselBridge inherits from BaseModel, ensuring
    consistent primary keys and audit timestamps.
    """

    __abstract__ = True

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


# ---------------------------------------------------------------------------
# Mixins
# ---------------------------------------------------------------------------


@declarative_mixin
class TenantMixin:
    """Mixin that adds org_id for multi-tenant row-level isolation.

    All tenant-scoped models include this mixin to ensure every query
    can be filtered by organization.
    """

    @declared_attr.directive
    def org_id(cls) -> Mapped[UUID]:
        return mapped_column(
            PG_UUID(as_uuid=True),
            ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
            doc="Organization (tenant) that owns this record",
        )


@declarative_mixin
class SoftDeleteMixin:
    """Mixin that adds soft delete support via deleted_at timestamp.

    Records with a non-null deleted_at are considered deleted but remain
    in the database for audit and recovery purposes. Query filters should
    exclude soft-deleted records by default.
    """

    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        doc="Timestamp when the record was soft-deleted; NULL means active",
    )

    @property
    def is_deleted(self) -> bool:
        """Return True if this record has been soft-deleted."""
        return self.deleted_at is not None


@declarative_mixin
class UserAuditMixin:
    """Mixin that tracks which user created and last updated a record."""

    @declared_attr.directive
    def created_by_id(cls) -> Mapped[Optional[UUID]]:
        return mapped_column(
            PG_UUID(as_uuid=True),
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        )

    @declared_attr.directive
    def updated_by_id(cls) -> Mapped[Optional[UUID]]:
        return mapped_column(
            PG_UUID(as_uuid=True),
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        )
