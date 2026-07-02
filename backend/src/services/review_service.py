"""
CounselBridge AI — Attorney Review Service

Manages the attorney review queue for questions that require human oversight.
Provides CRUD operations for review items, approval workflows, SLA tracking,
and integration with the LangGraph human-in-the-loop pattern.

Design principles:
- Every escalated question creates an immutable review item
- Attorneys can approve, reject, request more info, or edit responses
- SLA tracking ensures timely review
- All actions are audited
"""

from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import asyncpg

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://counselbridge:password@localhost:5432/counselbridge",
)

_DEFAULT_SLA_HOURS = int(os.environ.get("REVIEW_SLA_HOURS", "4"))
_ESCALATION_SLA_HOURS = int(os.environ.get("REVIEW_ESCALATION_SLA_HOURS", "24"))


class ReviewStatus(str, Enum):
    """Status of a review item in the queue."""

    PENDING = "PENDING"           # Awaiting attorney review
    ASSIGNED = "ASSIGNED"         # Assigned to a specific attorney
    IN_REVIEW = "IN_REVIEW"       # Attorney is actively reviewing
    APPROVED = "APPROVED"         # Attorney approved the AI draft
    REJECTED = "REJECTED"         # Attorney rejected — needs revision
    EDITED = "EDITED"             # Attorney edited the response
    REQUESTED_INFO = "REQUESTED_INFO"  # Attorney requested more information
    RESOLVED = "RESOLVED"         # Final resolution reached
    OVERDUE = "OVERDUE"           # Past SLA — escalated


class ReviewPriority(str, Enum):
    """Priority levels for review items."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class UrgencySource(str, Enum):
    """Source of urgency classification."""

    AI_CLASSIFIER = "AI_CLASSIFIER"
    CLIENT_FLAG = "CLIENT_FLAG"
    DEADLINE = "DEADLINE"
    MANUAL = "MANUAL"


@dataclass
class ReviewItem:
    """A single attorney review queue item."""

    id: str
    thread_id: str
    user_id: str
    client_id: str
    matter_id: Optional[str] = None
    org_id: Optional[str] = None

    original_query: str = ""
    ai_draft: Optional[str] = None
    citations: List[Dict[str, Any]] = field(default_factory=list)
    classification: Optional[str] = None
    routing_reason: Optional[str] = None
    risk_flags: List[str] = field(default_factory=list)

    status: ReviewStatus = ReviewStatus.PENDING
    priority: ReviewPriority = ReviewPriority.MEDIUM
    assigned_to: Optional[str] = None

    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    sla_deadline: Optional[str] = None
    resolved_at: Optional[str] = None

    attorney_notes: Optional[str] = None
    edited_response: Optional[str] = None
    rejection_reason: Optional[str] = None
    info_request: Optional[str] = None

    trace_log: List[Dict[str, Any]] = field(default_factory=list)


class ReviewError(Exception):
    """Raised when review service operations fail."""

    pass


# ── Review Service ─────────────────────────────────────────────────────────


class ReviewService:
    """Manages the attorney review queue and approval workflows.

    Integrates with the LangGraph human-in-the-loop pattern:
    - create_review_item: called when pipeline routes to ATTORNEY_REVIEW
    - approve_review: resumes pipeline with approved response
    - reject_review: sends back for revision
    - request_info: pauses pipeline for clarification
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
        default_sla_hours: int = _DEFAULT_SLA_HOURS,
    ) -> None:
        """Initialize the review service.

        Args:
            database_url: PostgreSQL connection string.
            default_sla_hours: Default SLA for review items.
        """
        self.database_url = database_url or _DATABASE_URL
        self.default_sla_hours = default_sla_hours

        logger.info(
            "ReviewService initialized: sla_hours=%d", default_sla_hours
        )

    # ── CRUD Operations ────────────────────────────────────────────────────

    async def create_review_item(
        self,
        thread_id: str,
        user_id: str,
        client_id: str,
        original_query: str,
        ai_draft: Optional[str] = None,
        citations: Optional[List[Dict[str, Any]]] = None,
        classification: Optional[str] = None,
        routing_reason: Optional[str] = None,
        risk_flags: Optional[List[str]] = None,
        matter_id: Optional[str] = None,
        org_id: Optional[str] = None,
        priority: ReviewPriority = ReviewPriority.MEDIUM,
    ) -> ReviewItem:
        """Create a new attorney review item.

        Called by the escalation_router_node when the pipeline decides
        a question needs attorney review.

        Args:
            thread_id: Conversation thread ID.
            user_id: User who submitted the question.
            client_id: Client identifier.
            original_query: The user's original question.
            ai_draft: Optional preliminary AI draft response.
            citations: Optional citations from retrieval.
            classification: Classification category.
            routing_reason: Why this was escalated.
            risk_flags: List of risk flags.
            matter_id: Optional matter ID.
            org_id: Optional organization ID.
            priority: Review priority.

        Returns:
            The created ReviewItem.

        Raises:
            ReviewError: If creation fails.
        """
        review_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        sla = now.replace(hour=now.hour + self.default_sla_hours)

        conn = await asyncpg.connect(self.database_url)
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO review_queue (
                    id, thread_id, user_id, client_id, matter_id, org_id,
                    original_query, ai_draft, citations,
                    classification, routing_reason, risk_flags,
                    status, priority,
                    created_at, updated_at, sla_deadline,
                    trace_log
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
                RETURNING id
                """,
                review_id,
                thread_id,
                user_id,
                client_id,
                matter_id,
                org_id,
                original_query,
                ai_draft,
                json.dumps(citations or []),
                classification,
                routing_reason,
                json.dumps(risk_flags or []),
                ReviewStatus.PENDING.value,
                priority.value,
                now,
                now,
                sla,
                json.dumps([
                    {
                        "action": "created",
                        "timestamp": now.isoformat(),
                        "reason": routing_reason or "Pipeline escalation",
                    }
                ]),
            )

            logger.info("Review item created: id=%s, thread=%s", review_id, thread_id)

            return ReviewItem(
                id=review_id,
                thread_id=thread_id,
                user_id=user_id,
                client_id=client_id,
                matter_id=matter_id,
                org_id=org_id,
                original_query=original_query,
                ai_draft=ai_draft,
                citations=citations or [],
                classification=classification,
                routing_reason=routing_reason,
                risk_flags=risk_flags or [],
                status=ReviewStatus.PENDING,
                priority=priority,
                created_at=now.isoformat(),
                updated_at=now.isoformat(),
                sla_deadline=sla.isoformat(),
                trace_log=[
                    {
                        "action": "created",
                        "timestamp": now.isoformat(),
                        "reason": routing_reason or "Pipeline escalation",
                    }
                ],
            )

        except Exception as exc:
            logger.error("Failed to create review item: %s", exc)
            raise ReviewError(f"Failed to create review item: {exc}") from exc

        finally:
            await conn.close()

    async def get_review_item(self, item_id: str) -> Optional[ReviewItem]:
        """Get a review item by ID.

        Args:
            item_id: Review item UUID.

        Returns:
            ReviewItem if found, None otherwise.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            row = await conn.fetchrow(
                "SELECT * FROM review_queue WHERE id = $1", item_id
            )
            if not row:
                return None
            return self._row_to_item(row)

        finally:
            await conn.close()

    async def get_review_queue(
        self,
        status: Optional[ReviewStatus] = None,
        priority: Optional[ReviewPriority] = None,
        assigned_to: Optional[str] = None,
        client_id: Optional[str] = None,
        matter_id: Optional[str] = None,
        org_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[ReviewItem]:
        """Get the attorney review queue with optional filters.

        Args:
            status: Filter by status.
            priority: Filter by priority.
            assigned_to: Filter by assigned attorney.
            client_id: Filter by client.
            matter_id: Filter by matter.
            org_id: Filter by organization.
            limit: Max items to return.
            offset: Pagination offset.

        Returns:
            List of ReviewItem objects.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            where_parts = ["1=1"]
            params: List[Any] = []
            param_idx = 1

            if status:
                where_parts.append(f"status = ${param_idx}")
                params.append(status.value)
                param_idx += 1

            if priority:
                where_parts.append(f"priority = ${param_idx}")
                params.append(priority.value)
                param_idx += 1

            if assigned_to:
                where_parts.append(f"assigned_to = ${param_idx}")
                params.append(assigned_to)
                param_idx += 1

            if client_id:
                where_parts.append(f"client_id = ${param_idx}")
                params.append(client_id)
                param_idx += 1

            if matter_id:
                where_parts.append(f"matter_id = ${param_idx}")
                params.append(matter_id)
                param_idx += 1

            if org_id:
                where_parts.append(f"org_id = ${param_idx}")
                params.append(org_id)
                param_idx += 1

            where_clause = " AND ".join(where_parts)

            query = f"""
                SELECT * FROM review_queue
                WHERE {where_clause}
                ORDER BY
                    CASE priority
                        WHEN 'CRITICAL' THEN 1
                        WHEN 'HIGH' THEN 2
                        WHEN 'MEDIUM' THEN 3
                        WHEN 'LOW' THEN 4
                    END,
                    created_at ASC
                LIMIT ${param_idx} OFFSET ${param_idx + 1}
            """
            params.extend([limit, offset])

            rows = await conn.fetch(query, *params)
            return [self._row_to_item(row) for row in rows]

        finally:
            await conn.close()

    # ── Attorney Actions ───────────────────────────────────────────────────

    async def approve_review(
        self,
        item_id: str,
        attorney_id: str,
        edited_response: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> ReviewItem:
        """Approve a review item, optionally with edits.

        Called when an attorney approves the AI's draft (possibly with edits).
        This action resumes the LangGraph pipeline.

        Args:
            item_id: Review item ID.
            attorney_id: ID of the approving attorney.
            edited_response: Optional edited version of the response.
            notes: Optional attorney notes.

        Returns:
            Updated ReviewItem.

        Raises:
            ReviewError: If the item is not in a reviewable state.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)

            # Determine final status
            final_status = ReviewStatus.EDITED.value if edited_response else ReviewStatus.APPROVED.value

            row = await conn.fetchrow(
                """
                UPDATE review_queue
                SET status = $1,
                    assigned_to = $2,
                    edited_response = COALESCE($3, edited_response),
                    attorney_notes = $4,
                    updated_at = $5,
                    resolved_at = $5,
                    trace_log = trace_log || $6::jsonb
                WHERE id = $7
                RETURNING *
                """,
                final_status,
                attorney_id,
                edited_response,
                notes,
                now,
                json.dumps([
                    {
                        "action": "approved" if not edited_response else "edited_and_approved",
                        "timestamp": now.isoformat(),
                        "attorney_id": attorney_id,
                        "notes": notes,
                    }
                ]),
                item_id,
            )

            if not row:
                raise ReviewError(f"Review item not found: {item_id}")

            logger.info("Review item approved: id=%s, attorney=%s", item_id, attorney_id)
            return self._row_to_item(row)

        finally:
            await conn.close()

    async def reject_review(
        self,
        item_id: str,
        attorney_id: str,
        reason: str,
    ) -> ReviewItem:
        """Reject a review item with a reason.

        The item may be sent back for revision or permanently rejected.

        Args:
            item_id: Review item ID.
            attorney_id: ID of the rejecting attorney.
            reason: Rejection reason.

        Returns:
            Updated ReviewItem.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)

            row = await conn.fetchrow(
                """
                UPDATE review_queue
                SET status = $1,
                    assigned_to = $2,
                    rejection_reason = $3,
                    updated_at = $4,
                    trace_log = trace_log || $5::jsonb
                WHERE id = $6
                RETURNING *
                """,
                ReviewStatus.REJECTED.value,
                attorney_id,
                reason,
                now,
                json.dumps([
                    {
                        "action": "rejected",
                        "timestamp": now.isoformat(),
                        "attorney_id": attorney_id,
                        "reason": reason,
                    }
                ]),
                item_id,
            )

            if not row:
                raise ReviewError(f"Review item not found: {item_id}")

            logger.info("Review item rejected: id=%s, attorney=%s, reason=%s", item_id, attorney_id, reason)
            return self._row_to_item(row)

        finally:
            await conn.close()

    async def request_info(
        self,
        item_id: str,
        attorney_id: str,
        question: str,
    ) -> ReviewItem:
        """Request additional information from the user.

        Pauses the pipeline until the user provides the requested info.

        Args:
            item_id: Review item ID.
            attorney_id: ID of the requesting attorney.
            question: Question to ask the user.

        Returns:
            Updated ReviewItem.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)

            row = await conn.fetchrow(
                """
                UPDATE review_queue
                SET status = $1,
                    assigned_to = $2,
                    info_request = $3,
                    updated_at = $4,
                    trace_log = trace_log || $5::jsonb
                WHERE id = $6
                RETURNING *
                """,
                ReviewStatus.REQUESTED_INFO.value,
                attorney_id,
                question,
                now,
                json.dumps([
                    {
                        "action": "requested_info",
                        "timestamp": now.isoformat(),
                        "attorney_id": attorney_id,
                        "question": question,
                    }
                ]),
                item_id,
            )

            if not row:
                raise ReviewError(f"Review item not found: {item_id}")

            logger.info("Info requested for review item: id=%s, question=%s", item_id, question)
            return self._row_to_item(row)

        finally:
            await conn.close()

    async def assign_review(
        self,
        item_id: str,
        attorney_id: str,
    ) -> ReviewItem:
        """Assign a review item to a specific attorney.

        Args:
            item_id: Review item ID.
            attorney_id: Attorney to assign to.

        Returns:
            Updated ReviewItem.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)

            row = await conn.fetchrow(
                """
                UPDATE review_queue
                SET status = $1,
                    assigned_to = $2,
                    updated_at = $3,
                    trace_log = trace_log || $4::jsonb
                WHERE id = $5
                RETURNING *
                """,
                ReviewStatus.ASSIGNED.value,
                attorney_id,
                now,
                json.dumps([
                    {
                        "action": "assigned",
                        "timestamp": now.isoformat(),
                        "attorney_id": attorney_id,
                    }
                ]),
                item_id,
            )

            if not row:
                raise ReviewError(f"Review item not found: {item_id}")

            logger.info("Review item assigned: id=%s, attorney=%s", item_id, attorney_id)
            return self._row_to_item(row)

        finally:
            await conn.close()

    # ── SLA Tracking ───────────────────────────────────────────────────────

    async def track_sla(self, item_id: str) -> Dict[str, Any]:
        """Check the SLA status of a review item.

        Args:
            item_id: Review item ID.

        Returns:
            SLA status dict with:
                - status: current item status
                - sla_deadline: ISO timestamp
                - time_remaining_minutes: float or None
                - is_overdue: boolean
                - overdue_by_minutes: float or 0
        """
        item = await self.get_review_item(item_id)
        if not item:
            raise ReviewError(f"Review item not found: {item_id}")

        now = datetime.now(timezone.utc)
        sla = datetime.fromisoformat(item.sla_deadline.replace("Z", "+00:00")) if item.sla_deadline else now

        time_remaining = (sla - now).total_seconds() / 60.0
        is_overdue = time_remaining < 0

        return {
            "item_id": item_id,
            "status": item.status.value if isinstance(item.status, ReviewStatus) else item.status,
            "sla_deadline": item.sla_deadline,
            "time_remaining_minutes": round(time_remaining, 1) if not is_overdue else None,
            "is_overdue": is_overdue,
            "overdue_by_minutes": round(-time_remaining, 1) if is_overdue else 0,
            "priority": item.priority.value if isinstance(item.priority, ReviewPriority) else item.priority,
        }

    async def check_overdue_items(self) -> List[Dict[str, Any]]:
        """Find all review items that have passed their SLA.

        Returns:
            List of overdue item summaries.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)

            rows = await conn.fetch(
                """
                SELECT id, thread_id, priority, sla_deadline, assigned_to, status
                FROM review_queue
                WHERE sla_deadline < $1
                  AND status NOT IN ('APPROVED', 'REJECTED', 'RESOLVED')
                ORDER BY priority ASC, created_at ASC
                """,
                now,
            )

            overdue = []
            for row in rows:
                sla = row["sla_deadline"]
                overdue_by = (now - sla).total_seconds() / 60.0 if sla else 0
                overdue.append({
                    "item_id": str(row["id"]),
                    "thread_id": row["thread_id"],
                    "priority": row["priority"],
                    "overdue_by_minutes": round(overdue_by, 1),
                    "assigned_to": row["assigned_to"],
                    "status": row["status"],
                })

            return overdue

        finally:
            await conn.close()

    async def escalate_overdue(self, item_id: str) -> ReviewItem:
        """Escalate an overdue review item.

        Marks the item as OVERDUE and extends the SLA.

        Args:
            item_id: Review item ID.

        Returns:
            Updated ReviewItem.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            now = datetime.now(timezone.utc)
            new_sla = now.replace(hour=now.hour + _ESCALATION_SLA_HOURS)

            row = await conn.fetchrow(
                """
                UPDATE review_queue
                SET status = $1,
                    priority = CASE
                        WHEN priority = 'LOW' THEN 'MEDIUM'::review_priority
                        WHEN priority = 'MEDIUM' THEN 'HIGH'::review_priority
                        WHEN priority = 'HIGH' THEN 'CRITICAL'::review_priority
                        ELSE priority
                    END,
                    sla_deadline = $2,
                    updated_at = $3,
                    trace_log = trace_log || $4::jsonb
                WHERE id = $5
                RETURNING *
                """,
                ReviewStatus.OVERDUE.value,
                new_sla,
                now,
                json.dumps([
                    {
                        "action": "escalated_overdue",
                        "timestamp": now.isoformat(),
                        "new_sla": new_sla.isoformat(),
                    }
                ]),
                item_id,
            )

            if not row:
                raise ReviewError(f"Review item not found: {item_id}")

            logger.warning("Review item escalated due to SLA breach: id=%s", item_id)
            return self._row_to_item(row)

        finally:
            await conn.close()

    # ── Internal Methods ───────────────────────────────────────────────────

    def _row_to_item(self, row: asyncpg.Record) -> ReviewItem:
        """Convert a database row to a ReviewItem dataclass."""
        trace_log = row["trace_log"]
        if isinstance(trace_log, str):
            import json
            trace_log = json.loads(trace_log)

        citations = row["citations"]
        if isinstance(citations, str):
            import json
            citations = json.loads(citations)

        risk_flags = row["risk_flags"]
        if isinstance(risk_flags, str):
            import json
            risk_flags = json.loads(risk_flags)

        return ReviewItem(
            id=str(row["id"]),
            thread_id=row["thread_id"],
            user_id=row["user_id"],
            client_id=row["client_id"],
            matter_id=row["matter_id"],
            org_id=row["org_id"],
            original_query=row["original_query"],
            ai_draft=row["ai_draft"],
            citations=citations or [],
            classification=row["classification"],
            routing_reason=row["routing_reason"],
            risk_flags=risk_flags or [],
            status=ReviewStatus(row["status"]),
            priority=ReviewPriority(row["priority"]),
            assigned_to=row["assigned_to"],
            created_at=row["created_at"].isoformat() if row["created_at"] else None,
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
            sla_deadline=row["sla_deadline"].isoformat() if row["sla_deadline"] else None,
            resolved_at=row["resolved_at"].isoformat() if row["resolved_at"] else None,
            attorney_notes=row["attorney_notes"],
            edited_response=row["edited_response"],
            rejection_reason=row["rejection_reason"],
            info_request=row["info_request"],
            trace_log=trace_log or [],
        )


# ── Convenience Functions ──────────────────────────────────────────────────

async def create_review_item_from_state(state: Dict[str, Any]) -> ReviewItem:
    """Create a review item from a LangGraph state dict.

    Convenience function for the escalation_router_node.

    Args:
        state: The current CounselBridgeState dict.

    Returns:
        Created ReviewItem.
    """
    service = ReviewService()

    # Extract info from state
    classification = state.get("routing_decision", "ATTORNEY_REVIEW")
    intake = state.get("intake_packet", {}) or {}

    return await service.create_review_item(
        thread_id=state.get("thread_id", ""),
        user_id=state.get("user_id", ""),
        client_id=state.get("client_id", ""),
        original_query=intake.get("normalized_query", state.get("message", "")),
        ai_draft=state.get("draft_response"),
        citations=state.get("citations"),
        classification=classification,
        routing_reason=state.get("routing_decision"),
        risk_flags=intake.get("sensitivity_flags"),
        matter_id=state.get("matter_id"),
        org_id=state.get("org_id"),
    )


# ── Singleton ──────────────────────────────────────────────────────────────

_review_service: Optional[ReviewService] = None


def get_review_service() -> ReviewService:
    """Get or create the singleton ReviewService."""
    global _review_service
    if _review_service is None:
        _review_service = ReviewService()
    return _review_service


def reset_review_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _review_service
    _review_service = None
