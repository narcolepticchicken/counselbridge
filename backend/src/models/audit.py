"""AuditEvent database model for CounselBridge.

Persists audit events to PostgreSQL for long-term retention and compliance.
The in-memory AuditEvent from core/audit.py is used for real-time processing,
and this model stores the permanent record.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import BaseModel, TenantMixin


# ---------------------------------------------------------------------------
# AuditEvent (Database Model)
# ---------------------------------------------------------------------------


class AuditEvent(BaseModel, TenantMixin):
    """Persistent audit event record in PostgreSQL.

    Provides an immutable, queryable audit trail for all significant
    actions in the CounselBridge system. Events are written once and
    never modified or deleted.

    For tamper-evident integrity, each event stores the previous hash
    and its own content hash, forming a cryptographic chain.
    """

    __tablename__ = "audit_events"

    # Event classification
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        doc="Event type code (e.g., 'user_login', 'document_uploaded')",
    )
    severity: Mapped[str] = mapped_column(
        String(20),
        default="info",
        nullable=False,
        index=True,
        doc="info, warning, error, critical",
    )

    # Actor (who performed the action)
    actor_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_type: Mapped[str] = mapped_column(
        String(20),
        default="user",
        nullable=False,
        doc="user, system, ai, integration",
    )
    actor_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        doc="Denormalized for audit resilience",
    )

    # Resource (what was affected)
    resource_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        doc="documents, users, matters, clients, etc.",
    )
    resource_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        doc="Human-readable description of the action",
    )

    # Structured details
    details: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Structured event-specific data",
    )

    # Client context
    ip_address: Mapped[Optional[str]] = mapped_column(
        String(45),
        nullable=True,
        doc="IPv4 or IPv6 address",
    )
    user_agent: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    request_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        doc="Request correlation ID for tracing",
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )

    # Tamper-evident chain
    previous_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        doc="SHA-256 hash of the previous event in the chain",
    )
    event_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
        doc="SHA-256 hash of this event's content",
    )

    # Retention
    retention_years: Mapped[int] = mapped_column(
        default=7,
        nullable=False,
        doc="Retention period in years (compliance requirement)",
    )

    def __repr__(self) -> str:
        return (
            f"<AuditEvent(type='{self.event_type}', "
            f"resource='{self.resource_type}:{self.resource_id}', "
            f"hash='{self.event_hash[:16]}...')>"
        )
