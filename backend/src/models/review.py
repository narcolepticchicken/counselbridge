"""Attorney review workflow models for CounselBridge.

Implements a structured review pipeline where AI-generated content
(legal responses, document summaries, etc.) must be reviewed and
approved by a licensed attorney before being finalized.

Models:
- AttorneyReviewItem: An item pending attorney review
- AttorneyAction: A specific action taken during review
- DraftResponse: A draft response that may undergo multiple review cycles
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
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import BaseModel, TenantMixin

if TYPE_CHECKING:
    from src.models.user import User


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ReviewItemType(str, Enum):
    """Type of content submitted for attorney review."""

    AI_RESPONSE = "ai_response"         # AI-generated chat response
    DOCUMENT_SUMMARY = "document_summary"  # AI-generated document summary
    LEGAL_MEMO = "legal_memo"           # AI-generated legal memo
    CONTRACT_DRAFT = "contract_draft"   # AI-generated contract
    PLEADING_DRAFT = "pleading_draft"   # AI-generated court filing
    RESEARCH_NOTE = "research_note"     # AI-generated research
    EMAIL_DRAFT = "email_draft"         # AI-generated correspondence


class ReviewStatus(str, Enum):
    """Status in the attorney review lifecycle."""

    PENDING = "pending"             # Awaiting review assignment
    ASSIGNED = "assigned"           # Assigned to a reviewer
    IN_REVIEW = "in_review"         # Actively being reviewed
    APPROVED = "approved"           # Reviewer approved
    REJECTED = "rejected"           # Reviewer rejected (needs revision)
    ESCALATED = "escalated"         # Escalated to senior attorney
    MODIFIED = "modified"           # Reviewer made modifications and approved
    WITHDRAWN = "withdrawn"         # Submitter withdrew the item


class ReviewPriority(str, Enum):
    """Priority level for review items."""

    URGENT = "urgent"               # Must be reviewed within hours
    HIGH = "high"                   # Review within 24 hours
    MEDIUM = "medium"               # Standard review (48-72 hours)
    LOW = "low"                     # Non-urgent


class ActionType(str, Enum):
    """Types of actions that can be taken during review."""

    ASSIGN = "assign"               # Assigned to reviewer
    APPROVE = "approve"             # Approved as-is
    APPROVE_WITH_CHANGES = "approve_with_changes"  # Approved after modifications
    REJECT = "reject"               # Rejected, needs revision
    REQUEST_INFO = "request_info"   # Requested additional information
    ESCALATE = "escalate"           # Escalated to senior attorney
    DELEGATE = "delegate"           # Delegated to another reviewer
    COMMENT = "comment"             # Added comment without decision
    MODIFY = "modify"               # Modified the content
    WITHDRAW = "withdraw"           # Withdrew from review


# ---------------------------------------------------------------------------
# AttorneyReviewItem
# ---------------------------------------------------------------------------


class AttorneyReviewItem(BaseModel, TenantMixin):
    """An item submitted for attorney review.

    Represents AI-generated content that requires human attorney
    review before being finalized or sent to clients. Each item
goes through a review lifecycle with full audit trail.
    """

    __tablename__ = "attorney_review_items"

    # Classification
    item_type: Mapped[ReviewItemType] = mapped_column(
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        doc="Brief description of the item under review",
    )
    status: Mapped[ReviewStatus] = mapped_column(
        default=ReviewStatus.PENDING,
        nullable=False,
    )
    priority: Mapped[ReviewPriority] = mapped_column(
        default=ReviewPriority.MEDIUM,
        nullable=False,
    )

    # Content
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="The AI-generated content being reviewed",
    )
    original_content: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Original unmodified AI output before any edits",
    )
    context: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Context that was provided to the AI (e.g., user query)",
    )
    ai_model: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="AI model that generated the content",
    )
    ai_confidence: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        doc="AI confidence score (0-1)",
    )

    # Source references
    matter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chat_message_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_documents: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of source document references",
    )

    # Assignment
    submitter_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewer_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    escalated_to_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # SLA tracking
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    assigned_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    review_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    due_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="SLA deadline for completing the review",
    )

    # Relationships
    actions: Mapped[List["AttorneyAction"]] = relationship(
        "AttorneyAction",
        back_populates="review_item",
        lazy="selectin",
        order_by="AttorneyAction.created_at",
    )

    def __repr__(self) -> str:
        return (
            f"<AttorneyReviewItem(type='{self.item_type}', "
            f"status='{self.status}')>"
        )


# ---------------------------------------------------------------------------
# AttorneyAction
# ---------------------------------------------------------------------------


class AttorneyAction(BaseModel, TenantMixin):
    """A single action taken during the attorney review process.

    Actions form a complete audit trail of every decision,
    modification, and communication during review.
    """

    __tablename__ = "attorney_actions"

    action_type: Mapped[ActionType] = mapped_column(
        nullable=False,
    )
    comment: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Attorney's explanation for the action",
    )
    content_diff: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Diff of changes made (for modify/approve_with_changes)",
    )

    # Modified content (if applicable)
    modified_content: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="The content after attorney modifications",
    )

    # Risk assessment
    risk_flag: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Whether the reviewer flagged ethical or legal risk",
    )
    risk_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    review_item_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("attorney_review_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="The attorney who performed this action",
    )
    previous_reviewer_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="For reassign/delegate: the previous reviewer",
    )

    # SQLAlchemy relationships
    review_item: Mapped["AttorneyReviewItem"] = relationship(
        "AttorneyReviewItem",
        back_populates="actions",
        foreign_keys=[review_item_id],
    )

    def __repr__(self) -> str:
        return f"<AttorneyAction(type='{self.action_type}', review_item={self.review_item_id})>"


# ---------------------------------------------------------------------------
# DraftResponse
# ---------------------------------------------------------------------------


class DraftResponse(BaseModel, TenantMixin):
    """A draft legal response that may undergo multiple review cycles.

    DraftResponses represent the output of the AI assistant that
    is intended for external consumption (e.g., to a client).
    They go through a formal review pipeline before being finalized.
    """

    __tablename__ = "draft_responses"

    # Content
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    original_draft: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="The original AI-generated draft before any edits",
    )
    final_content: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="The attorney-approved final version",
    )

    # Classification
    response_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="e.g., 'email', 'letter', 'memo', 'pleading'",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="draft",
        nullable=False,
        doc="draft, in_review, approved, rejected, sent, archived",
    )

    # Source context
    matter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    thread_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_threads.id", ondelete="SET NULL"),
        nullable=True,
    )
    client_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("clients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Review tracking
    review_item_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("attorney_review_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(
        default=1,
        nullable=False,
        doc="Version number after revisions",
    )
    revision_count: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )

    # Authorship
    ai_generated_by: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="AI model that generated the draft",
    )
    reviewed_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    approved_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Delivery tracking
    sent_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    sent_via: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        doc="email, portal, download",
    )
    recipient_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"<DraftResponse(title='{self.title}', status='{self.status}')>"
