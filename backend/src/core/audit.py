"""Audit logging and tamper-evident decision tracing for CounselBridge.

Provides a complete audit trail for all significant actions in the system,
with cryptographic chaining to detect tampering. Also supports AI decision
tracing for compliance and explainability requirements.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AuditEventType(str, Enum):
    """Enumeration of auditable event types."""

    # Authentication
    USER_LOGIN = "user_login"
    USER_LOGOUT = "user_logout"
    USER_LOGIN_FAILED = "user_login_failed"
    TOKEN_REFRESHED = "token_refreshed"
    PASSWORD_CHANGED = "password_changed"
    MFA_ENABLED = "mfa_enabled"

    # User management
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DEACTIVATED = "user_deactivated"
    USER_REACTIVATED = "user_reactivated"

    # Organization / Tenant
    ORG_CREATED = "org_created"
    ORG_UPDATED = "org_updated"
    ORG_DELETED = "org_deleted"

    # Client / Matter
    CLIENT_CREATED = "client_created"
    CLIENT_UPDATED = "client_updated"
    MATTER_CREATED = "matter_created"
    MATTER_UPDATED = "matter_updated"
    MATTER_CLOSED = "matter_closed"

    # Documents
    DOCUMENT_UPLOADED = "document_uploaded"
    DOCUMENT_DELETED = "document_deleted"
    DOCUMENT_VIEWED = "document_viewed"
    DOCUMENT_DOWNLOADED = "document_downloaded"
    DOCUMENT_VERSION_CREATED = "document_version_created"
    DOCUMENT_REDACTED = "document_redacted"

    # Chat / AI
    CHAT_MESSAGE_SENT = "chat_message_sent"
    AI_RESPONSE_GENERATED = "ai_response_generated"
    AI_ESCALATION_TRIGGERED = "ai_escalation_triggered"

    # Review workflow
    ITEM_SUBMITTED_FOR_REVIEW = "item_submitted_for_review"
    REVIEW_APPROVED = "review_approved"
    REVIEW_REJECTED = "review_rejected"
    REVIEW_ESCALATED = "review_escalated"
    DRAFT_CREATED = "draft_created"

    # Policy
    POLICY_RULE_TRIGGERED = "policy_rule_triggered"
    ESCALATION_RULE_TRIGGERED = "escalation_rule_triggered"

    # System
    SYSTEM_BACKUP = "system_backup"
    SYSTEM_RESTORE = "system_restore"
    SETTINGS_CHANGED = "settings_changed"
    EXPORT_REQUESTED = "export_requested"


class AuditSeverity(str, Enum):
    """Severity classification for audit events."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ReviewActionType(str, Enum):
    """Types of actions taken during attorney review."""

    APPROVE = "approve"
    REJECT = "reject"
    MODIFY = "modify"
    ESCALATE = "escalate"
    REQUEST_INFO = "request_info"
    DELEGATE = "delegate"


# ---------------------------------------------------------------------------
# Audit Event Model
# ---------------------------------------------------------------------------


class AuditEvent:
    """Represents a single auditable event in the system.

    Audit events are immutable records of significant actions.
    They form a tamper-evident chain through cryptographic hashing.
    """

    def __init__(
        self,
        event_type: AuditEventType,
        actor_id: Optional[UUID] = None,
        actor_type: str = "user",
        org_id: Optional[UUID] = None,
        resource_type: str = "",
        resource_id: Optional[str] = None,
        action: str = "",
        severity: AuditSeverity = AuditSeverity.INFO,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        previous_hash: Optional[str] = None,
    ) -> None:
        self.id = uuid4()
        self.event_type = event_type
        self.actor_id = actor_id
        self.actor_type = actor_type
        self.org_id = org_id
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.action = action
        self.severity = severity
        self.details = details or {}
        self.ip_address = ip_address
        self.user_agent = user_agent
        self.timestamp = datetime.now(timezone.utc)
        self.previous_hash = previous_hash
        self.event_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """Compute the SHA-256 hash of this audit event.

        The hash includes the event content and the previous hash,
        forming a tamper-evident chain (blockchain-style integrity).
        """
        data = {
            "id": str(self.id),
            "event_type": self.event_type.value,
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "actor_type": self.actor_type,
            "org_id": str(self.org_id) if self.org_id else None,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "action": self.action,
            "severity": self.severity.value,
            "details": json.dumps(self.details, sort_keys=True, default=str),
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "timestamp": self.timestamp.isoformat(),
            "previous_hash": self.previous_hash,
        }
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def verify_integrity(self) -> bool:
        """Verify that the stored hash matches the event content.

        Returns:
            True if the event has not been tampered with.
        """
        return self.event_hash == self._compute_hash()

    def verify_chain(self, previous_event: Optional["AuditEvent"] = None) -> bool:
        """Verify this event's link to the previous event in the chain.

        Args:
            previous_event: The preceding AuditEvent in the chain, if any.

        Returns:
            True if the chain link is valid.
        """
        if previous_event is None:
            # First event in chain - previous_hash should be a genesis marker
            return self.previous_hash is not None
        expected_previous_hash = previous_event.event_hash
        return self.previous_hash == expected_previous_hash

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the audit event to a dictionary."""
        return {
            "id": str(self.id),
            "event_type": self.event_type.value,
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "actor_type": self.actor_type,
            "org_id": str(self.org_id) if self.org_id else None,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "action": self.action,
            "severity": self.severity.value,
            "details": self.details,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "timestamp": self.timestamp.isoformat(),
            "previous_hash": self.previous_hash,
            "event_hash": self.event_hash,
        }


# ---------------------------------------------------------------------------
# Decision Trace Model
# ---------------------------------------------------------------------------


class DecisionTrace:
    """Traces an AI decision for compliance and explainability.

    Captures the inputs, reasoning steps, and outputs of AI-generated
    content to provide an auditable trail for legal review.
    """

    def __init__(
        self,
        trace_type: str,
        org_id: Optional[UUID] = None,
        thread_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        input_context: Optional[Dict[str, Any]] = None,
        model_used: str = "",
        prompt_version: str = "",
        raw_response: str = "",
        confidence_score: Optional[float] = None,
        citations: Optional[list] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.id = uuid4()
        self.trace_type = trace_type
        self.org_id = org_id
        self.thread_id = thread_id
        self.user_id = user_id
        self.input_context = input_context or {}
        self.model_used = model_used
        self.prompt_version = prompt_version
        self.raw_response = raw_response
        self.confidence_score = confidence_score
        self.citations = citations or []
        self.metadata = metadata or {}
        self.created_at = datetime.now(timezone.utc)
        self.trace_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """Compute a tamper-evident hash of this decision trace."""
        data = {
            "id": str(self.id),
            "trace_type": self.trace_type,
            "org_id": str(self.org_id) if self.org_id else None,
            "thread_id": str(self.thread_id) if self.thread_id else None,
            "user_id": str(self.user_id) if self.user_id else None,
            "input_context": json.dumps(self.input_context, sort_keys=True, default=str),
            "model_used": self.model_used,
            "prompt_version": self.prompt_version,
            "raw_response": self.raw_response,
            "confidence_score": self.confidence_score,
            "citations": json.dumps(self.citations, sort_keys=True, default=str),
            "metadata": json.dumps(self.metadata, sort_keys=True, default=str),
            "created_at": self.created_at.isoformat(),
        }
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the decision trace to a dictionary."""
        return {
            "id": str(self.id),
            "trace_type": self.trace_type,
            "org_id": str(self.org_id) if self.org_id else None,
            "thread_id": str(self.thread_id) if self.thread_id else None,
            "user_id": str(self.user_id) if self.user_id else None,
            "input_context": self.input_context,
            "model_used": self.model_used,
            "prompt_version": self.prompt_version,
            "raw_response": self.raw_response,
            "confidence_score": self.confidence_score,
            "citations": self.citations,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "trace_hash": self.trace_hash,
        }


# ---------------------------------------------------------------------------
# In-memory chain storage (production would use persistent storage)
# ---------------------------------------------------------------------------

# Simple in-memory store for the last known hash in the chain per organization
_last_hash_store: Dict[str, Optional[str]] = {}


def _get_last_hash(org_id: Optional[UUID] = None) -> Optional[str]:
    """Get the last hash in the audit chain for an organization."""
    key = str(org_id) if org_id else "global"
    return _last_hash_store.get(key)


def _set_last_hash(org_id: Optional[UUID] = None, hash_value: Optional[str] = None) -> None:
    """Store the last hash in the audit chain for an organization."""
    key = str(org_id) if org_id else "global"
    _last_hash_store[key] = hash_value


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def log_audit_event(
    event_type: AuditEventType,
    actor_id: Optional[UUID] = None,
    actor_type: str = "user",
    org_id: Optional[UUID] = None,
    resource_type: str = "",
    resource_id: Optional[str] = None,
    action: str = "",
    severity: AuditSeverity = AuditSeverity.INFO,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditEvent:
    """Create and log an audit event with tamper-evident chaining.

    This function creates an AuditEvent, links it to the previous event
    in the chain via cryptographic hashing, and logs it. In production,
    the event should also be persisted to the audit database table.

    Args:
        event_type: The type of event being logged.
        actor_id: UUID of the user/system that performed the action.
        actor_type: Type of actor ("user", "system", "ai").
        org_id: Organization UUID for tenant isolation.
        resource_type: Category of the affected resource.
        resource_id: Identifier of the affected resource.
        action: Human-readable description of the action.
        severity: Severity level of the event.
        details: Additional structured data about the event.
        ip_address: Client IP address, if applicable.
        user_agent: Client user agent string, if applicable.

    Returns:
        The created AuditEvent with its computed hash.
    """
    previous_hash = _get_last_hash(org_id)
    if previous_hash is None:
        # Genesis hash for first event in the chain
        genesis_data = f"counselbridge_audit_chain:{org_id or 'global'}:{datetime.now(timezone.utc).isoformat()}"
        previous_hash = hashlib.sha256(genesis_data.encode("utf-8")).hexdigest()

    event = AuditEvent(
        event_type=event_type,
        actor_id=actor_id,
        actor_type=actor_type,
        org_id=org_id,
        resource_type=resource_type,
        resource_id=resource_id,
        action=action,
        severity=severity,
        details=details,
        ip_address=ip_address,
        user_agent=user_agent,
        previous_hash=previous_hash,
    )

    # Update the chain
    _set_last_hash(org_id, event.event_hash)

    # Log the event
    log_method = {
        AuditSeverity.INFO: logger.info,
        AuditSeverity.WARNING: logger.warning,
        AuditSeverity.ERROR: logger.error,
        AuditSeverity.CRITICAL: logger.critical,
    }.get(severity, logger.info)

    log_method(
        "AUDIT: %s | actor=%s | org=%s | resource=%s:%s | action=%s | hash=%s",
        event_type.value,
        str(actor_id) if actor_id else "system",
        str(org_id) if org_id else "global",
        resource_type,
        resource_id or "-",
        action,
        event.event_hash[:16],
    )

    # TODO: Persist to database audit table
    # await db.execute(insert(AuditEventModel).values(event.to_dict()))

    return event


def trace_decision(
    trace_type: str,
    org_id: Optional[UUID] = None,
    thread_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
    input_context: Optional[Dict[str, Any]] = None,
    model_used: str = "",
    prompt_version: str = "",
    raw_response: str = "",
    confidence_score: Optional[float] = None,
    citations: Optional[list] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> DecisionTrace:
    """Create an AI decision trace for compliance logging.

    Captures the full context of an AI-generated decision for later
    review, regulatory compliance, and explainability.

    Args:
        trace_type: Category of decision (e.g., "chat_response").
        org_id: Organization UUID.
        thread_id: Chat thread UUID if applicable.
        user_id: User who triggered the AI.
        input_context: Structured input sent to the AI model.
        model_used: Name of the AI model (e.g., "gpt-4o").
        prompt_version: Version identifier of the prompt template.
        raw_response: The raw text response from the AI.
        confidence_score: Optional confidence metric.
        citations: Source citations used by the AI.
        metadata: Additional structured metadata.

    Returns:
        The created DecisionTrace with its tamper-evident hash.
    """
    trace = DecisionTrace(
        trace_type=trace_type,
        org_id=org_id,
        thread_id=thread_id,
        user_id=user_id,
        input_context=input_context,
        model_used=model_used,
        prompt_version=prompt_version,
        raw_response=raw_response,
        confidence_score=confidence_score,
        citations=citations,
        metadata=metadata,
    )

    logger.info(
        "DECISION_TRACE: type=%s | org=%s | thread=%s | model=%s | hash=%s",
        trace_type,
        str(org_id) if org_id else "global",
        str(thread_id) if thread_id else "-",
        model_used,
        trace.trace_hash[:16],
    )

    # TODO: Persist to database decision_traces table
    # await db.execute(insert(DecisionTraceModel).values(trace.to_dict()))

    return trace


def verify_audit_chain(events: list) -> bool:
    """Verify the integrity of a sequence of audit events.

    Args:
        events: A list of AuditEvent instances in chronological order.

    Returns:
        True if the entire chain is valid and untampered.
    """
    if not events:
        return True

    # Verify first event
    if not events[0].verify_integrity():
        return False

    # Verify chain links
    for i in range(1, len(events)):
        if not events[i].verify_integrity():
            return False
        if not events[i].verify_chain(events[i - 1]):
            return False

    return True
