"""CounselBridge database models.

Import all models here to ensure they are registered with
SQLAlchemy's metadata for table creation and migrations.
"""

from __future__ import annotations

# Base must be imported first for SQLAlchemy metadata
from src.core.database import Base
from src.models.base import BaseModel, SoftDeleteMixin, TenantMixin, UserAuditMixin

# Core models
from src.models.user import Permission, Role, User, role_permissions, user_roles
from src.models.client import Client, ClientType, Matter, MatterPriority, MatterStatus, Organization
from src.models.document import (
    Document,
    DocumentChunk,
    DocumentType,
    DocumentVersion,
    ProcessingStatus,
)
from src.models.chat import Channel, ChannelType, ChatMessage, ChatThread, MessageRole, MessageStatus
from src.models.review import (
    ActionType,
    AttorneyAction,
    AttorneyReviewItem,
    DraftResponse,
    ReviewItemType,
    ReviewPriority,
    ReviewStatus,
)
from src.models.audit import AuditEvent
from src.models.policy import EscalationRule, PolicyRule

__all__ = [
    # SQLAlchemy Base (for Alembic)
    "Base",
    # Base
    "BaseModel",
    "TenantMixin",
    "SoftDeleteMixin",
    "UserAuditMixin",
    # User / RBAC
    "User",
    "Role",
    "Permission",
    "user_roles",
    "role_permissions",
    # Client
    "Organization",
    "Client",
    "Matter",
    "ClientType",
    "MatterStatus",
    "MatterPriority",
    # Document
    "Document",
    "DocumentVersion",
    "DocumentChunk",
    "DocumentType",
    "ProcessingStatus",
    # Chat
    "Channel",
    "ChannelType",
    "ChatThread",
    "ChatMessage",
    "MessageRole",
    "MessageStatus",
    # Review
    "AttorneyReviewItem",
    "AttorneyAction",
    "DraftResponse",
    "ReviewItemType",
    "ReviewStatus",
    "ReviewPriority",
    "ActionType",
    # Audit
    "AuditEvent",
    # Policy
    "PolicyRule",
    "EscalationRule",
]
