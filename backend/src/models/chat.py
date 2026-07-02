"""Chat and messaging models for CounselBridge.

Supports two chat paradigms:
- Channel: Persistent team chat rooms (similar to Slack channels)
- ChatThread: AI conversation threads tied to a matter
- ChatMessage: Individual messages within threads or channels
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

from src.models.base import BaseModel, SoftDeleteMixin, TenantMixin

if TYPE_CHECKING:
    from src.models.user import User


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ChannelType(str, Enum):
    """Type of communication channel."""

    PUBLIC = "public"           # Open to all organization members
    PRIVATE = "private"         # Invite-only
    DIRECT = "direct"           # One-on-one messaging
    AI_ASSISTANT = "ai_assistant"  # AI-powered assistant channel


class MessageRole(str, Enum):
    """Role of the message sender."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class MessageStatus(str, Enum):
    """Processing status of a message."""

    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    PENDING_REVIEW = "pending_review"  # AI response awaiting attorney review
    APPROVED = "approved"
    REJECTED = "rejected"
    MODIFIED = "modified"


# ---------------------------------------------------------------------------
# Channel
# ---------------------------------------------------------------------------


class Channel(BaseModel, TenantMixin):
    """A persistent chat channel for team communication.

    Channels can be public (all org members), private (invite-only),
    direct (one-on-one), or AI assistant channels.
    """

    __tablename__ = "channels"

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    topic: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    channel_type: Mapped[ChannelType] = mapped_column(
        default=ChannelType.PUBLIC,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Settings
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    archived_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Matter association (optional)
    matter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Creator
    created_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage",
        back_populates="channel",
        lazy="selectin",
        order_by="ChatMessage.created_at",
    )

    def __repr__(self) -> str:
        return f"<Channel(name='{self.name}', type='{self.channel_type}')>"


# ---------------------------------------------------------------------------
# ChatThread
# ---------------------------------------------------------------------------


class ChatThread(BaseModel, TenantMixin):
    """An AI conversation thread tied to a specific matter.

    ChatThreads represent ongoing AI-assisted legal conversations.
    Each thread maintains its own context and can be resumed.
    Threads support attorney review workflows where AI responses
    must be approved before being sent to users.
    """

    __tablename__ = "chat_threads"

    title: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        doc="Auto-generated or user-provided thread title",
    )
    summary: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="AI-generated summary of the conversation",
    )

    # Status
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        nullable=False,
        doc="active, closed, archived",
    )
    is_pinned: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Context
    matter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="The user who owns this thread",
    )

    # Review workflow
    review_required: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        doc="Whether AI responses require attorney review",
    )
    auto_approve_threshold: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        doc="Confidence score threshold for auto-approval (0-1)",
    )

    # Token tracking
    total_input_tokens: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )
    total_output_tokens: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )
    message_count: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )

    # Timestamps
    last_message_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage",
        back_populates="thread",
        lazy="selectin",
        order_by="ChatMessage.created_at",
    )

    def __repr__(self) -> str:
        return f"<ChatThread(id={self.id}, status='{self.status}')>"


# ---------------------------------------------------------------------------
# ChatMessage
# ---------------------------------------------------------------------------


class ChatMessage(BaseModel):
    """A single message in a chat thread or channel.

    Messages can be from users, the AI assistant, or the system.
    AI-generated messages include review status tracking for
    attorney oversight workflows.
    """

    __tablename__ = "chat_messages"

    # Content
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    role: Mapped[MessageRole] = mapped_column(
        nullable=False,
    )

    # Source tracking (for AI messages)
    model_used: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="AI model that generated this message (e.g., 'gpt-4o')",
    )
    prompt_version: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Version of the prompt template used",
    )

    # Review workflow (for AI-generated messages)
    status: Mapped[MessageStatus] = mapped_column(
        default=MessageStatus.SENT,
        nullable=False,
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
    review_comment: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    original_content: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Original AI response before attorney modification",
    )

    # Citations (for RAG-based responses)
    citations: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of citation objects with document references",
    )
    source_documents: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of source document IDs used for this response",
    )

    # Token usage
    input_tokens: Mapped[Optional[int]] = mapped_column(
        nullable=True,
    )
    output_tokens: Mapped[Optional[int]] = mapped_column(
        nullable=True,
    )

    # Relationships
    thread_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_threads.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    channel_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    sender_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="NULL for AI/system messages",
    )
    parent_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
        doc="For threaded replies",
    )

    # SQLAlchemy relationships
    thread: Mapped[Optional["ChatThread"]] = relationship(
        "ChatThread",
        back_populates="messages",
        foreign_keys=[thread_id],
    )
    channel: Mapped[Optional["Channel"]] = relationship(
        "Channel",
        back_populates="messages",
        foreign_keys=[channel_id],
    )

    def __repr__(self) -> str:
        return f"<ChatMessage(role='{self.role}', thread={self.thread_id})>"
