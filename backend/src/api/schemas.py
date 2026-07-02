"""
CounselBridge API Pydantic Schemas

All request and response models for the REST API layer.
Uses Pydantic v2 style (model_config, Field, etc.)
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ============================================================================
# Enums
# ============================================================================

class UserRole(str, Enum):
    USER = "user"
    ATTORNEY = "attorney"
    ADMIN = "admin"
    SUPERADMIN = "superadmin"


class MatterStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"
    PENDING = "pending"
    ON_HOLD = "on_hold"


class MatterPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class DocumentStatus(str, Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    INDEXED = "indexed"
    ERROR = "error"
    REPROCESSING = "reprocessing"


class DocumentType(str, Enum):
    CONTRACT = "contract"
    PLEADING = "pleading"
    CORRESPONDENCE = "correspondence"
    MEMO = "memo"
    BRIEF = "brief"
    DISCOVERY = "discovery"
    OTHER = "other"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"
    INFO_REQUESTED = "info_requested"


class ReviewPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ChatSource(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ClassificationType(str, Enum):
    QUESTION = "question"
    DRAFTING = "drafting"
    RESEARCH = "research"
    ESCALATION = "escalation"
    ADMINISTRATIVE = "administrative"


class EscalationReason(str, Enum):
    HIGH_RISK = "high_risk"
    CONFLICT = "conflict"
    COMPLEXITY = "complexity"
    JURISDICTION = "jurisdiction"
    SENSITIVE = "sensitive"
    POLICY = "policy"
    USER_REQUEST = "user_request"


class AuditAction(str, Enum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    EXPORT = "export"
    ESCALATE = "escalate"
    APPROVE = "approve"
    REJECT = "reject"
    REPROCESS = "reprocess"


# ============================================================================
# Pagination / Shared
# ============================================================================

class PaginationParams(BaseModel):
    skip: int = Field(0, ge=0)
    limit: int = Field(100, ge=1, le=500)


class PaginatedResponse(BaseModel):
    total: int = Field(..., description="Total number of matching records")
    skip: int = Field(..., description="Number of records skipped")
    limit: int = Field(..., description="Page size")
    items: List[Any] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Auth
# ============================================================================

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=255, description="Email or username")
    password: str = Field(..., min_length=1, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token TTL in seconds")
    user: "UserResponse"


class RefreshTokenRequest(BaseModel):
    refresh_token: str


# ============================================================================
# Users
# ============================================================================

class UserCreate(BaseModel):
    email: str = Field(..., max_length=255)
    first_name: str = Field(..., max_length=100)
    last_name: str = Field(..., max_length=100)
    password: str = Field(..., min_length=8, max_length=255)
    role: UserRole = UserRole.USER
    org_id: Optional[str] = None
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, v: str) -> str:
        return v.lower().strip()


class UserUpdate(BaseModel):
    email: Optional[str] = Field(None, max_length=255)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, min_length=8, max_length=255)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    first_name: str
    last_name: str
    role: UserRole
    org_id: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None


class UserRoleAssignment(BaseModel):
    roles: List[UserRole]


# ============================================================================
# Clients
# ============================================================================

class ClientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    contact_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = None
    org_id: Optional[str] = None


class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    contact_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = None


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None
    org_id: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    matters_count: int = Field(0, description="Number of associated matters")


# ============================================================================
# Matters
# ============================================================================

class MatterCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    status: MatterStatus = MatterStatus.OPEN
    priority: MatterPriority = MatterPriority.MEDIUM
    case_number: Optional[str] = Field(None, max_length=100)
    jurisdiction: Optional[str] = Field(None, max_length=255)
    assignee_id: Optional[str] = None
    client_id: Optional[str] = None


class MatterUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[MatterStatus] = None
    priority: Optional[MatterPriority] = None
    case_number: Optional[str] = Field(None, max_length=100)
    jurisdiction: Optional[str] = Field(None, max_length=255)
    assignee_id: Optional[str] = None


class MatterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: Optional[str] = None
    status: MatterStatus
    priority: MatterPriority
    case_number: Optional[str] = None
    jurisdiction: Optional[str] = None
    client_id: str
    assignee_id: Optional[str] = None
    org_id: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    documents_count: int = Field(0)


# ============================================================================
# Documents
# ============================================================================

class DocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    document_type: DocumentType = DocumentType.OTHER
    description: Optional[str] = None
    matter_id: Optional[str] = None
    client_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    document_type: Optional[DocumentType] = None
    description: Optional[str] = None
    matter_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class DocumentUpload(BaseModel):
    """Schema for multipart upload metadata (fields alongside the file)."""

    title: Optional[str] = Field(None, max_length=255)
    document_type: DocumentType = DocumentType.OTHER
    matter_id: Optional[str] = None
    client_id: Optional[str] = None
    description: Optional[str] = None


class DocumentVersion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    file_hash: str
    file_size: int
    created_by: str
    created_at: datetime
    change_summary: Optional[str] = None


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    document_type: DocumentType
    description: Optional[str] = None
    file_name: Optional[str] = None
    file_size: Optional[int] = None
    file_hash: Optional[str] = None
    mime_type: Optional[str] = None
    status: DocumentStatus
    matter_id: Optional[str] = None
    client_id: Optional[str] = None
    org_id: Optional[str] = None
    uploaded_by: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    version_count: int = Field(0)


# ============================================================================
# Chat
# ============================================================================

class ClassificationResult(BaseModel):
    """Output of the AI classification step on an incoming message."""

    message_type: ClassificationType
    confidence: float = Field(..., ge=0.0, le=1.0)
    topics: List[str] = Field(default_factory=list)
    entities: List[Dict[str, Any]] = Field(default_factory=list)
    predicted_escalation: bool = False
    escalation_reasons: List[EscalationReason] = Field(default_factory=list)
    jurisdiction: Optional[str] = None


class RoutingDecision(BaseModel):
    """Outcome of the routing engine after classification."""

    route: Literal["direct_answer", "escalate", "drafting", "research"]
    classification: ClassificationResult
    reasoning: str
    estimated_complexity: int = Field(1, ge=1, le=5)
    required_review: bool = False
    suggested_assignee_id: Optional[str] = None


class Citation(BaseModel):
    """A citation to a document chunk returned by the search pipeline."""

    document_id: str
    document_title: str
    chunk_index: int
    score: float
    excerpt: str
    page_number: Optional[int] = None


class ChatMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    thread_id: Optional[str] = None
    matter_id: Optional[str] = None
    client_id: Optional[str] = None


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    thread_id: str
    source: ChatSource
    content: str
    citations: List[Citation] = Field(default_factory=list)
    classification: Optional[ClassificationResult] = None
    routing: Optional[RoutingDecision] = None
    requires_review: bool = False
    review_item_id: Optional[str] = None
    token_count: Optional[int] = None
    created_at: datetime


class ChatThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: Optional[str] = None
    matter_id: Optional[str] = None
    client_id: Optional[str] = None
    user_id: str
    org_id: Optional[str] = None
    status: str = "active"
    message_count: int = 0
    requires_review: bool = False
    created_at: datetime
    updated_at: Optional[datetime] = None
    messages: List[ChatMessageResponse] = Field(default_factory=list)


# ============================================================================
# Review
# ============================================================================

class ReviewItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    thread_id: str
    message_id: str
    status: ReviewStatus
    priority: ReviewPriority
    classification: Optional[ClassificationResult] = None
    original_content: str
    suggested_response: Optional[str] = None
    edited_response: Optional[str] = None
    reviewer_notes: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    escalation_reasons: List[EscalationReason] = Field(default_factory=list)
    created_at: datetime


class ReviewActionRequest(BaseModel):
    notes: Optional[str] = None
    edited_content: Optional[str] = None
    assignee_id: Optional[str] = None


class ReviewQueueFilter(BaseModel):
    status: Optional[ReviewStatus] = None
    priority: Optional[ReviewPriority] = None
    reviewer_id: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


class ReviewStats(BaseModel):
    total_pending: int
    total_approved: int
    total_rejected: int
    total_edited: int
    avg_review_time_seconds: Optional[float] = None
    by_priority: Dict[str, int] = Field(default_factory=dict)
    by_status: Dict[str, int] = Field(default_factory=dict)


# ============================================================================
# Audit
# ============================================================================

class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    action: AuditAction
    actor_id: str
    actor_email: str
    resource_type: str
    resource_id: str
    org_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AuditLogFilter(BaseModel):
    action: Optional[AuditAction] = None
    actor_id: Optional[str] = None
    resource_type: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


# ============================================================================
# Admin
# ============================================================================

class ClientSettings(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    client_id: str
    auto_escalation_enabled: bool = True
    escalation_threshold: float = 0.7
    allowed_document_types: List[str] = Field(default_factory=lambda: list(DocumentType))
    max_upload_size_mb: int = 50
    retention_days: int = 2555  # 7 years
    custom_prompts: Dict[str, str] = Field(default_factory=dict)
    updated_at: Optional[datetime] = None


class ClientSettingsUpdate(BaseModel):
    auto_escalation_enabled: Optional[bool] = None
    escalation_threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    allowed_document_types: Optional[List[str]] = None
    max_upload_size_mb: Optional[int] = Field(None, ge=1, le=500)
    retention_days: Optional[int] = None
    custom_prompts: Optional[Dict[str, str]] = None


class PolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    policy_type: str
    rules: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    org_id: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class PolicyUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class EvalResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    metric_name: str
    score: float
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class PlatformStats(BaseModel):
    total_users: int
    total_clients: int
    total_matters: int
    total_documents: int
    total_chat_messages: int
    total_reviews: int
    documents_by_status: Dict[str, int] = Field(default_factory=dict)
    reviews_by_status: Dict[str, int] = Field(default_factory=dict)
    messages_last_7d: int = 0
    avg_response_time_ms: Optional[float] = None


# ============================================================================
# Search
# ============================================================================

class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    matter_id: Optional[str] = None
    client_id: Optional[str] = None
    document_type: Optional[DocumentType] = None
    top_k: int = Field(10, ge=1, le=100)
    filters: Dict[str, Any] = Field(default_factory=dict)


class SearchResultItem(BaseModel):
    document_id: str
    document_title: str
    chunk_index: int
    score: float
    excerpt: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    query: str
    results: List[SearchResultItem] = Field(default_factory=list)
    total_results: int
    search_time_ms: float


class SearchSuggestion(BaseModel):
    suggestions: List[str] = Field(default_factory=list)
