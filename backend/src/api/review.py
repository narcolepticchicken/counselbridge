"""
CounselBridge Attorney Review API

Queue management and review actions for attorney oversight of AI-generated
responses. Supports approve, reject, edit, and request-info workflows.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.exceptions import NotFoundError, AuthorizationError, ConflictError, ValidationError
from counselbridge.models.review import ReviewItem, ReviewStatus, ReviewPriority, EscalationReason
from counselbridge.models.chat import ChatMessage, ChatSource
from counselbridge.models.user import User, UserRole

from .deps import (
    get_db,
    get_current_user,
    require_permissions,
    require_attorney_or_above,
    PaginationDep,
)
from .schemas import (
    ReviewItemResponse,
    ReviewActionRequest,
    ReviewStats,
    ReviewQueueFilter,
    AuditEventResponse,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/review", tags=["review"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _apply_review_org_filter(stmt, user: User):
    """Scope review queries to the user's org unless superadmin."""
    if not user.is_superadmin:
        stmt = stmt.where(ReviewItem.org_id == user.org_id)
    return stmt


def _ensure_reviewer_access(user: User, review_item: ReviewItem) -> None:
    """Verify the user can act on a review item."""
    if user.is_superadmin:
        return
    if str(review_item.org_id) != str(user.org_id):
        raise AuthorizationError("Review item is outside your organization")
    # Only attorneys, admins, or superadmins can review
    if not (user.is_attorney or user.is_admin or user.is_superadmin):
        raise AuthorizationError("Only attorneys and admins can perform reviews")


# ---------------------------------------------------------------------------
# GET /api/v1/review/queue
# ---------------------------------------------------------------------------

@router.get(
    "/queue",
    response_model=PaginatedResponse,
    summary="Review queue (filtered, sorted)",
)
async def get_review_queue(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    mine_only: bool = Query(False, description="Only items assigned to me"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="asc or desc"),
) -> PaginatedResponse:
    """
    List review items in the queue.

    Attorneys see items in their org; superadmins see all.
    Default sort: newest first.
    """
    stmt = select(ReviewItem)
    stmt = _apply_review_org_filter(stmt, current_user)

    if status:
        stmt = stmt.where(ReviewItem.status == status)
    if priority:
        stmt = stmt.where(ReviewItem.priority == priority)
    if mine_only:
        stmt = stmt.where(ReviewItem.reviewed_by == current_user.id)
    if date_from:
        stmt = stmt.where(ReviewItem.created_at >= date_from)
    if date_to:
        stmt = stmt.where(ReviewItem.created_at <= date_to)

    # Pending items first, then by priority
    if sort_order.lower() == "asc":
        stmt = stmt.order_by(
            ReviewItem.created_at.asc()
            if sort_by == "created_at"
            else ReviewItem.priority.asc()
        )
    else:
        stmt = stmt.order_by(
            ReviewItem.created_at.desc()
            if sort_by == "created_at"
            else ReviewItem.priority.desc()
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = stmt.offset(pagination["skip"]).limit(pagination["limit"])
    result = await db.execute(stmt)
    items = result.scalars().all()

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[ReviewItemResponse.model_validate(item) for item in items],
    )


# ---------------------------------------------------------------------------
# GET /api/v1/review/items/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/items/{item_id}",
    response_model=ReviewItemResponse,
    summary="Get a review item detail",
)
async def get_review_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewItemResponse:
    """Retrieve detailed information about a single review item."""
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    return ReviewItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# PUT /api/v1/review/items/{id}/approve
# ---------------------------------------------------------------------------

@router.put(
    "/items/{item_id}/approve",
    response_model=ReviewItemResponse,
    summary="Approve review item and send response",
)
async def approve_review_item(
    item_id: str,
    req: ReviewActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewItemResponse:
    """
    Approve a pending review item and send the AI response to the user.

    Updates the review item status to APPROVED and marks the associated
    chat message as approved.
    """
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    if item.status != ReviewStatus.PENDING.value:
        raise ConflictError(f"Review item is already {item.status}")

    item.status = ReviewStatus.APPROVED.value
    item.reviewed_by = current_user.id
    item.reviewed_at = datetime.now(timezone.utc)
    item.reviewer_notes = req.notes or item.reviewer_notes
    item.edited_response = req.edited_content or item.suggested_response
    db.add(item)

    # Update the assistant message to reflect approval
    msg = await db.get(ChatMessage, item.message_id)
    if msg:
        msg.requires_review = False
        if req.edited_content:
            msg.content = req.edited_content
        db.add(msg)

    # Update thread review status
    from counselbridge.models.chat import ChatThread

    thread = await db.get(ChatThread, item.thread_id)
    if thread:
        # Check if any other pending reviews for this thread
        pending_count_result = await db.execute(
            select(func.count())
            .select_from(ReviewItem)
            .where(
                ReviewItem.thread_id == item.thread_id,
                ReviewItem.status == ReviewStatus.PENDING.value,
            )
        )
        pending_count = pending_count_result.scalar() or 0
        if pending_count == 0:
            thread.requires_review = False
        db.add(thread)

    logger.info("Review item %s approved by user %s", item_id, current_user.id)
    return ReviewItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# PUT /api/v1/review/items/{id}/reject
# ---------------------------------------------------------------------------

@router.put(
    "/items/{item_id}/reject",
    response_model=ReviewItemResponse,
    summary="Reject a review item",
)
async def reject_review_item(
    item_id: str,
    req: ReviewActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewItemResponse:
    """
    Reject a pending review item.

    The AI response will not be sent. The attorney may provide notes
    explaining why the response was rejected.
    """
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    if item.status != ReviewStatus.PENDING.value:
        raise ConflictError(f"Review item is already {item.status}")

    item.status = ReviewStatus.REJECTED.value
    item.reviewed_by = current_user.id
    item.reviewed_at = datetime.now(timezone.utc)
    item.reviewer_notes = req.notes or item.reviewer_notes
    db.add(item)

    # Update thread review status
    from counselbridge.models.chat import ChatThread

    thread = await db.get(ChatThread, item.thread_id)
    if thread:
        pending_count_result = await db.execute(
            select(func.count())
            .select_from(ReviewItem)
            .where(
                ReviewItem.thread_id == item.thread_id,
                ReviewItem.status == ReviewStatus.PENDING.value,
            )
        )
        pending_count = pending_count_result.scalar() or 0
        if pending_count == 0:
            thread.requires_review = False
        db.add(thread)

    logger.info("Review item %s rejected by user %s", item_id, current_user.id)
    return ReviewItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# PUT /api/v1/review/items/{id}/edit
# ---------------------------------------------------------------------------

@router.put(
    "/items/{item_id}/edit",
    response_model=ReviewItemResponse,
    summary="Edit review response and send",
)
async def edit_review_item(
    item_id: str,
    req: ReviewActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewItemResponse:
    """
    Edit the AI-generated response before sending.

    The edited content replaces the original response and is sent to the user.
    """
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    if item.status != ReviewStatus.PENDING.value:
        raise ConflictError(f"Review item is already {item.status}")

    if not req.edited_content:
        raise ValidationError("Edited content is required for edit action")

    item.status = ReviewStatus.EDITED.value
    item.edited_response = req.edited_content
    item.reviewed_by = current_user.id
    item.reviewed_at = datetime.now(timezone.utc)
    item.reviewer_notes = req.notes or item.reviewer_notes
    db.add(item)

    # Update the assistant message with edited content
    msg = await db.get(ChatMessage, item.message_id)
    if msg:
        msg.content = req.edited_content
        msg.requires_review = False
        db.add(msg)

    # Update thread
    from counselbridge.models.chat import ChatThread

    thread = await db.get(ChatThread, item.thread_id)
    if thread:
        pending_count_result = await db.execute(
            select(func.count())
            .select_from(ReviewItem)
            .where(
                ReviewItem.thread_id == item.thread_id,
                ReviewItem.status == ReviewStatus.PENDING.value,
            )
        )
        if (pending_count_result.scalar() or 0) == 0:
            thread.requires_review = False
        db.add(thread)

    logger.info("Review item %s edited and approved by user %s", item_id, current_user.id)
    return ReviewItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# PUT /api/v1/review/items/{id}/request-info
# ---------------------------------------------------------------------------

@router.put(
    "/items/{item_id}/request-info",
    response_model=ReviewItemResponse,
    summary="Request more information",
)
async def request_more_info(
    item_id: str,
    req: ReviewActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewItemResponse:
    """
    Request more information before making a decision.

    Status is set to INFO_REQUESTED; a system note is added to the thread.
    """
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    if item.status != ReviewStatus.PENDING.value:
        raise ConflictError(f"Review item is already {item.status}")

    item.status = "info_requested"
    item.reviewed_by = current_user.id
    item.reviewed_at = datetime.now(timezone.utc)
    item.reviewer_notes = req.notes or "More information requested"
    db.add(item)

    # Add a system message to the thread
    system_msg = ChatMessage(
        id=func.gen_random_uuid().cast(str) if hasattr(func, "gen_random_uuid") else str(__import__("uuid").uuid4()),
        thread_id=item.thread_id,
        source=ChatSource.SYSTEM.value,
        content=f"An attorney has requested more information: {req.notes or 'Please provide additional details.'}",
        org_id=item.org_id,
    )
    db.add(system_msg)

    logger.info("Review item %s info requested by user %s", item_id, current_user.id)
    return ReviewItemResponse.model_validate(item)


# ---------------------------------------------------------------------------
# GET /api/v1/review/items/{id}/audit
# ---------------------------------------------------------------------------

@router.get(
    "/items/{item_id}/audit",
    response_model=List[AuditEventResponse],
    summary="Audit trail for a review item",
)
async def get_review_audit(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AuditEventResponse]:
    """
    Retrieve the audit trail for a review item.

    Returns all events related to the review item's lifecycle.
    """
    item = await db.get(ReviewItem, item_id)
    if item is None:
        raise NotFoundError("Review item not found")

    _ensure_reviewer_access(current_user, item)

    # TODO: query actual audit log table
    # For now, return synthetic events based on the review item state
    events = []
    from .schemas import AuditAction

    events.append(
        AuditEventResponse(
            id=f"audit_{item_id}_created",
            action=AuditAction.CREATE,
            actor_id=item.id,  # placeholder — should be the AI service ID
            actor_email="system@counselbridge.ai",
            resource_type="review_item",
            resource_id=item_id,
            org_id=item.org_id,
            details={"classification_type": item.classification_type},
            created_at=item.created_at,
        )
    )

    if item.reviewed_at:
        action_map = {
            ReviewStatus.APPROVED.value: AuditAction.APPROVE,
            ReviewStatus.REJECTED.value: AuditAction.REJECT,
            "info_requested": AuditAction.UPDATE,
            ReviewStatus.EDITED.value: AuditAction.UPDATE,
        }
        events.append(
            AuditEventResponse(
                id=f"audit_{item_id}_reviewed",
                action=action_map.get(item.status, AuditAction.UPDATE),
                actor_id=item.reviewed_by or "unknown",
                actor_email="reviewer@counselbridge.ai",  # placeholder
                resource_type="review_item",
                resource_id=item_id,
                org_id=item.org_id,
                details={"status": item.status, "notes": item.reviewer_notes},
                created_at=item.reviewed_at,
            )
        )

    return events


# ---------------------------------------------------------------------------
# GET /api/v1/review/stats
# ---------------------------------------------------------------------------

@router.get(
    "/stats",
    response_model=ReviewStats,
    summary="Review statistics",
)
async def get_review_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewStats:
    """
    Aggregated statistics about the review queue.

    Includes counts by status, priority, and average review time.
    """
    stmt = select(ReviewItem)
    if not current_user.is_superadmin:
        stmt = stmt.where(ReviewItem.org_id == current_user.org_id)

    result = await db.execute(stmt)
    all_items = result.scalars().all()

    by_status = {}
    by_priority = {}
    total_pending = 0
    total_approved = 0
    total_rejected = 0
    total_edited = 0
    review_times = []

    for item in all_items:
        # By status
        by_status[item.status] = by_status.get(item.status, 0) + 1
        # By priority
        by_priority[item.priority] = by_priority.get(item.priority, 0) + 1

        if item.status == ReviewStatus.PENDING.value:
            total_pending += 1
        elif item.status == ReviewStatus.APPROVED.value:
            total_approved += 1
        elif item.status == ReviewStatus.REJECTED.value:
            total_rejected += 1
        elif item.status == ReviewStatus.EDITED.value:
            total_edited += 1

        # Review time calculation
        if item.reviewed_at and item.created_at:
            review_times.append(
                (item.reviewed_at - item.created_at).total_seconds()
            )

    avg_time = sum(review_times) / len(review_times) if review_times else None

    return ReviewStats(
        total_pending=total_pending,
        total_approved=total_approved,
        total_rejected=total_rejected,
        total_edited=total_edited,
        avg_review_time_seconds=avg_time,
        by_priority=by_priority,
        by_status=by_status,
    )
