"""Policy and escalation rule models for CounselBridge.

Enables configurable governance policies that control AI behavior,
enforce compliance, and trigger human escalation when needed.

Models:
- PolicyRule: Configurable rules that constrain AI operations
- EscalationRule: Conditions that trigger human attorney review
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    Boolean,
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
# PolicyRule
# ---------------------------------------------------------------------------


class PolicyRule(BaseModel, TenantMixin):
    """A configurable governance rule that controls AI behavior.

    Policy rules allow organizations to define constraints on
    what the AI can and cannot do. Rules are evaluated at runtime
    and can block, warn, or log AI actions.

    Examples:
    - "AI cannot provide legal advice to non-clients"
    - "AI must cite sources for all factual claims"
    - "AI cannot draft settlement agreements above $10K"
    - "All contract drafts must be reviewed by partner"
    """

    __tablename__ = "policy_rules"

    # Identity
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    rule_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        doc="Machine-readable rule identifier (e.g., 'AI_NO_LEGAL_ADVICE_PUBLIC')",
    )

    # Scope
    rule_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="block, warn, log, require_approval, require_citation",
    )
    applies_to: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="all, chat, document, contract, pleading, email",
    )
    practice_area: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="If set, rule only applies to this practice area",
    )

    # Conditions (structured JSON for rule engine)
    conditions: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Structured conditions for when the rule applies",
    )
    condition_logic: Mapped[str] = mapped_column(
        String(20),
        default="all",
        nullable=False,
        doc="all (AND), any (OR) - how conditions are combined",
    )

    # Action configuration
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="block, warn, log, escalate, require_review",
    )
    action_config: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Additional configuration for the action",
    )
    message_template: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Message shown to user when rule is triggered",
    )

    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    priority: Mapped[int] = mapped_column(
        default=100,
        nullable=False,
        doc="Lower numbers = higher priority (evaluated first)",
    )
    effective_from: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    effective_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Audit
    created_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_modified_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    violation_count: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def is_currently_effective(self) -> bool:
        """Check if the rule is currently in effect.

        Returns:
            True if the rule is active and within its effective date range.
        """
        if not self.is_active:
            return False
        now = datetime.utcnow()
        if self.effective_from and now < self.effective_from:
            return False
        if self.effective_until and now > self.effective_until:
            return False
        return True

    def __repr__(self) -> str:
        return f"<PolicyRule(code='{self.rule_code}', type='{self.rule_type}')>"


# ---------------------------------------------------------------------------
# EscalationRule
# ---------------------------------------------------------------------------


class EscalationRule(BaseModel, TenantMixin):
    """A rule that triggers escalation to human attorneys.

    Escalation rules define conditions under which AI-generated
    content or user interactions must be reviewed by a licensed
    attorney. These are critical for compliance and risk management.

    Examples:
    - "Escalate when AI confidence < 0.7"
    - "Escalate all contract drafts above $50K"
    - "Escalate when user asks about criminal law"
    - "Escalate when privileged information may be disclosed"
    """

    __tablename__ = "escalation_rules"

    # Identity
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Trigger conditions
    trigger_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="confidence_threshold, keyword_match, practice_area, document_type, manual",
    )
    trigger_config: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        doc="Structured trigger configuration",
    )

    # Escalation target
    escalate_to_role: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="Role name of default assignee (e.g., 'Senior Partner')",
    )
    escalate_to_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notification_channels: Mapped[str] = mapped_column(
        String(200),
        default="email",
        nullable=False,
        doc="Comma-separated: email, sms, push, slack",
    )

    # SLA
    response_sla_hours: Mapped[int] = mapped_column(
        default=24,
        nullable=False,
        doc="Expected response time in hours",
    )
    escalation_on_breach: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        doc="Escalate further if SLA is breached",
    )

    # Scope
    applies_to: Mapped[str] = mapped_column(
        String(50),
        default="all",
        nullable=False,
        doc="all, chat, documents, contracts, pleadings",
    )
    matter_type_filter: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        doc="Comma-separated matter types this applies to",
    )
    practice_area_filter: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        doc="Comma-separated practice areas",
    )

    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    priority: Mapped[int] = mapped_column(
        default=100,
        nullable=False,
    )

    # Statistics
    trigger_count: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )
    avg_resolution_hours: Mapped[Optional[float]] = mapped_column(
        nullable=True,
    )
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Audit
    created_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"<EscalationRule(name='{self.name}', trigger='{self.trigger_type}')>"
