"""Organization, Client, and Matter models for CounselBridge.

These models form the core of the legal practice management:
- Organization: The tenant (law firm / legal department)
- Client: A client of the organization
- Matter: A legal case or matter belonging to a client
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import BaseModel, SoftDeleteMixin, TenantMixin

if TYPE_CHECKING:
    from src.models.user import User


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class MatterStatus(str, Enum):
    """Status lifecycle for a legal matter."""

    INTAKE = "intake"           # Initial review / triage
    ACTIVE = "active"           # Open and being worked
    PENDING = "pending"         # Awaiting client or third party
    IN_REVIEW = "in_review"     # Under internal review
    SETTLED = "settled"         # Resolved by agreement
    CLOSED = "closed"           # Completed / archived
    ON_HOLD = "on_hold"         # Temporarily suspended


class MatterPriority(str, Enum):
    """Priority level for a matter."""

    CRITICAL = "critical"       # Urgent, immediate attention
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    ROUTINE = "routine"         # Standard processing


class ClientType(str, Enum):
    """Classification of client entities."""

    INDIVIDUAL = "individual"
    CORPORATION = "corporation"
    NONPROFIT = "nonprofit"
    GOVERNMENT = "government"
    PARTNERSHIP = "partnership"
    TRUST = "trust"


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------


class Organization(BaseModel):
    """A tenant organization in CounselBridge.

    Represents a law firm, corporate legal department, or other
    legal entity that uses the platform. All data is scoped to
    an organization for multi-tenant isolation.
    """

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        doc="URL-safe identifier for the organization",
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Contact
    primary_email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    primary_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    website: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )

    # Address
    address_line1: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    address_line2: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    city: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    state: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    postal_code: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
    )
    country: Mapped[Optional[str]] = mapped_column(
        String(2),
        nullable=True,
        doc="ISO 3166-1 alpha-2 country code",
    )

    # Settings
    timezone: Mapped[str] = mapped_column(
        String(50),
        default="America/New_York",
        nullable=False,
    )
    locale: Mapped[str] = mapped_column(
        String(10),
        default="en_US",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # Subscription / Billing
    subscription_tier: Mapped[str] = mapped_column(
        String(20),
        default="standard",
        nullable=False,
    )
    subscription_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    seat_count: Mapped[int] = mapped_column(
        default=5,
        nullable=False,
        doc="Maximum number of user seats",
    )

    # Branding
    logo_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    favicon_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )

    # Relationships
    users: Mapped[List["User"]] = relationship(
        "User",
        back_populates="org",
        lazy="selectin",
    )
    clients: Mapped[List["Client"]] = relationship(
        "Client",
        back_populates="org",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Organization(name='{self.name}', slug='{self.slug}')>"


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class Client(BaseModel, TenantMixin, SoftDeleteMixin):
    """A client entity that the organization represents.

    Clients can be individuals, corporations, nonprofits, etc.
    Each client belongs to exactly one organization.
    """

    __tablename__ = "clients"

    # Identity
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    client_number: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        doc="Internal client reference number",
    )
    client_type: Mapped[ClientType] = mapped_column(
        default=ClientType.INDIVIDUAL,
        nullable=False,
    )

    # Contact
    primary_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    primary_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    secondary_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    secondary_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )

    # Address
    address_line1: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    address_line2: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    city: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    state: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    postal_code: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
    )
    country: Mapped[Optional[str]] = mapped_column(
        String(2),
        nullable=True,
        doc="ISO 3166-1 alpha-2 country code",
    )

    # Details
    industry: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # Relationships
    org: Mapped["Organization"] = relationship(
        "Organization",
        back_populates="clients",
    )
    matters: Mapped[List["Matter"]] = relationship(
        "Matter",
        back_populates="client",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Client(name='{self.name}', org_id={self.org_id})>"


# ---------------------------------------------------------------------------
# Matter
# ---------------------------------------------------------------------------


class Matter(BaseModel, TenantMixin, SoftDeleteMixin):
    """A legal matter or case in the CounselBridge system.

    Matters are the central unit of legal work, belonging to a client
    and progressing through a defined status lifecycle.
    """

    __tablename__ = "matters"

    # Identity
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )
    matter_number: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        doc="Internal matter reference number",
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Classification
    status: Mapped[MatterStatus] = mapped_column(
        default=MatterStatus.INTAKE,
        nullable=False,
    )
    priority: Mapped[MatterPriority] = mapped_column(
        default=MatterPriority.MEDIUM,
        nullable=False,
    )
    practice_area: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        doc="e.g., 'litigation', 'contracts', 'IP', 'employment'",
    )

    # Client relationship
    client_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("clients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Assignment
    lead_attorney_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    team_members: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of assigned user IDs",
    )

    # Timeline
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    target_close_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Financial
    billing_type: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        doc="hourly, fixed, contingency, pro_bono",
    )
    budget: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        doc="Matter budget in the organization's currency",
    )

    # AI Settings
    ai_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        doc="Whether AI features are enabled for this matter",
    )
    review_required: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        doc="Whether AI outputs require attorney review",
    )

    # Metadata
    source: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Origin of the matter (e.g., 'web_form', 'email', 'manual')",
    )
    tags: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of tag strings",
    )

    # Relationships
    client: Mapped["Client"] = relationship(
        "Client",
        back_populates="matters",
    )

    def __repr__(self) -> str:
        return f"<Matter(title='{self.title}', status='{self.status}')>"
