"""
CounselBridge Admin API

Platform administration endpoints: audit log, statistics, client settings,
policy management, and evaluation results.
All endpoints require admin or superadmin role.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.exceptions import NotFoundError, AuthorizationError
from counselbridge.models.user import User, UserRole
from counselbridge.models.client import Client
from counselbridge.models.matter import Matter
from counselbridge.models.document import Document
from counselbridge.models.chat import ChatMessage, ChatThread
from counselbridge.models.review import ReviewItem

from .deps import get_db, get_current_user, require_admin, PaginationDep
from .schemas import (
    AuditEventResponse,
    AuditLogFilter,
    AuditAction,
    PlatformStats,
    ClientSettings,
    ClientSettingsUpdate,
    PolicyResponse,
    PolicyUpdate,
    EvalResultResponse,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# GET /api/v1/admin/audit-log
# ---------------------------------------------------------------------------

@router.get(
    "/audit-log",
    response_model=PaginatedResponse,
    dependencies=[require_admin()],
    summary="Platform audit log (filtered)",
)
async def get_audit_log(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    action: Optional[str] = Query(None, description="Filter by action type"),
    actor_id: Optional[str] = Query(None, description="Filter by actor user ID"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
) -> PaginatedResponse:
    """
    Retrieve the platform audit log with optional filters.

    Admins see their org's events; superadmins see all.
    """
    # TODO: replace with actual AuditLog model query
    # Stub: return synthetic paginated data

    synthetic_events = [
        AuditEventResponse(
            id=f"audit_{i:04d}",
            action=AuditAction.LOGIN if i % 5 == 0 else AuditAction.READ,
            actor_id=f"user_{i % 10}",
            actor_email=f"user{i%10}@example.com",
            resource_type="session" if i % 5 == 0 else "document",
            resource_id=f"res_{i:04d}",
            org_id=current_user.org_id,
            ip_address=f"203.0.113.{i % 255}",  # RFC 5737 documentation range (synthetic)
            details={"user_agent": "Mozilla/5.0"},
            created_at=datetime.now(timezone.utc) - timedelta(minutes=i * 10),
        )
        for i in range(100)
    ]

    # Apply filters
    filtered = synthetic_events
    if action:
        filtered = [e for e in filtered if e.action.value == action]
    if actor_id:
        filtered = [e for e in filtered if e.actor_id == actor_id]
    if resource_type:
        filtered = [e for e in filtered if e.resource_type == resource_type]
    if date_from:
        filtered = [e for e in filtered if e.created_at >= date_from]
    if date_to:
        filtered = [e for e in filtered if e.created_at <= date_to]

    # Tenant isolation on stub data
    if not current_user.is_superadmin:
        filtered = [e for e in filtered if e.org_id == current_user.org_id]

    total = len(filtered)
    start = pagination["skip"]
    end = start + pagination["limit"]
    page_items = filtered[start:end]

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=page_items,
    )


# ---------------------------------------------------------------------------
# GET /api/v1/admin/stats
# ---------------------------------------------------------------------------

@router.get(
    "/stats",
    response_model=PlatformStats,
    dependencies=[require_admin()],
    summary="Platform statistics",
)
async def get_platform_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlatformStats:
    """
    Aggregated platform-wide statistics.

    Returns counts of users, clients, matters, documents, chat messages,
    reviews, and breakdowns by status.
    """
    # Build base queries scoped to org (unless superadmin)
    user_stmt = select(func.count()).select_from(User).where(User.deleted_at.is_(None))
    client_stmt = select(func.count()).select_from(Client).where(Client.deleted_at.is_(None))
    matter_stmt = select(func.count()).select_from(Matter).where(Matter.deleted_at.is_(None))
    doc_stmt = select(func.count()).select_from(Document).where(Document.deleted_at.is_(None))
    msg_stmt = select(func.count()).select_from(ChatMessage)
    review_stmt = select(func.count()).select_from(ReviewItem)

    if not current_user.is_superadmin:
        user_stmt = user_stmt.where(User.org_id == current_user.org_id)
        client_stmt = client_stmt.where(Client.org_id == current_user.org_id)
        matter_stmt = matter_stmt.where(Matter.org_id == current_user.org_id)
        doc_stmt = doc_stmt.where(Document.org_id == current_user.org_id)
        msg_stmt = msg_stmt.where(ChatMessage.org_id == current_user.org_id)
        review_stmt = review_stmt.where(ReviewItem.org_id == current_user.org_id)

    total_users = (await db.execute(user_stmt)).scalar() or 0
    total_clients = (await db.execute(client_stmt)).scalar() or 0
    total_matters = (await db.execute(matter_stmt)).scalar() or 0
    total_documents = (await db.execute(doc_stmt)).scalar() or 0
    total_messages = (await db.execute(msg_stmt)).scalar() or 0
    total_reviews = (await db.execute(review_stmt)).scalar() or 0

    # Documents by status
    doc_status_stmt = (
        select(Document.status, func.count())
        .where(Document.deleted_at.is_(None))
        .group_by(Document.status)
    )
    if not current_user.is_superadmin:
        doc_status_stmt = doc_status_stmt.where(Document.org_id == current_user.org_id)
    doc_status_result = await db.execute(doc_status_stmt)
    documents_by_status = {row[0]: row[1] for row in doc_status_result.all()}

    # Reviews by status
    review_status_stmt = (
        select(ReviewItem.status, func.count())
        .group_by(ReviewItem.status)
    )
    if not current_user.is_superadmin:
        review_status_stmt = review_status_stmt.where(ReviewItem.org_id == current_user.org_id)
    review_status_result = await db.execute(review_status_stmt)
    reviews_by_status = {row[0]: row[1] for row in review_status_result.all()}

    # Messages in last 7 days
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_msg_stmt = select(func.count()).select_from(ChatMessage).where(
        ChatMessage.created_at >= seven_days_ago
    )
    if not current_user.is_superadmin:
        recent_msg_stmt = recent_msg_stmt.where(ChatMessage.org_id == current_user.org_id)
    messages_last_7d = (await db.execute(recent_msg_stmt)).scalar() or 0

    return PlatformStats(
        total_users=total_users,
        total_clients=total_clients,
        total_matters=total_matters,
        total_documents=total_documents,
        total_chat_messages=total_messages,
        total_reviews=total_reviews,
        documents_by_status=documents_by_status,
        reviews_by_status=reviews_by_status,
        messages_last_7d=messages_last_7d,
        avg_response_time_ms=None,  # TODO: calculate from message timing data
    )


# ---------------------------------------------------------------------------
# GET /api/v1/admin/clients/{id}/settings
# ---------------------------------------------------------------------------

@router.get(
    "/clients/{client_id}/settings",
    response_model=ClientSettings,
    dependencies=[require_admin()],
    summary="Get client settings",
)
async def get_client_settings(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientSettings:
    """
    Retrieve configuration settings for a client.

    Includes auto-escalation rules, allowed document types, retention policy.
    """
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Client is outside your organization")

    # TODO: query actual ClientSettings model
    # Stub response
    return ClientSettings(
        id=f"settings_{client_id}",
        client_id=client_id,
        auto_escalation_enabled=True,
        escalation_threshold=0.7,
        allowed_document_types=["contract", "pleading", "correspondence", "memo", "brief", "discovery", "other"],
        max_upload_size_mb=50,
        retention_days=2555,
        custom_prompts={
            "escalation_note": "This request has been escalated for attorney review.",
            "drafting_disclaimer": "Drafts require final review by a licensed attorney.",
        },
    )


# ---------------------------------------------------------------------------
# PUT /api/v1/admin/clients/{id}/settings
# ---------------------------------------------------------------------------

@router.put(
    "/clients/{client_id}/settings",
    response_model=ClientSettings,
    dependencies=[require_admin()],
    summary="Update client settings",
)
async def update_client_settings(
    client_id: str,
    req: ClientSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientSettings:
    """Update configuration settings for a client."""
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Client is outside your organization")

    # TODO: persist to ClientSettings model
    logger.info(
        "Client settings updated for %s by %s: %s",
        client_id,
        current_user.id,
        req.model_dump(exclude_unset=True),
    )

    # Return updated settings (stub)
    current = await get_client_settings(client_id, db, current_user)
    update_data = req.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(current, key) and value is not None:
            setattr(current, key, value)
    current.updated_at = datetime.now(timezone.utc)
    return current


# ---------------------------------------------------------------------------
# GET /api/v1/admin/policies
# ---------------------------------------------------------------------------

@router.get(
    "/policies",
    response_model=PaginatedResponse,
    dependencies=[require_admin()],
    summary="List policies",
)
async def list_policies(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    policy_type: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
) -> PaginatedResponse:
    """
    List platform policies (escalation, retention, access control).

    Admins see their org's policies; superadmins see all.
    """
    # TODO: replace with actual Policy model query
    synthetic_policies = [
        PolicyResponse(
            id=f"policy_{i:03d}",
            name=f"Escalation Policy {i}",
            description="Controls when AI responses are escalated to attorneys",
            policy_type="escalation" if i % 3 == 0 else "retention" if i % 3 == 1 else "access",
            rules={
                "min_confidence": 0.5 + i * 0.05,
                "auto_escalate": i % 2 == 0,
                "review_required_types": ["drafting", "high_risk"],
            },
            is_active=True,
            org_id=current_user.org_id if not current_user.is_superadmin else (f"org_{i%5}" if i % 5 != 0 else None),
            created_at=datetime.now(timezone.utc) - timedelta(days=i),
        )
        for i in range(20)
    ]

    filtered = synthetic_policies
    if policy_type:
        filtered = [p for p in filtered if p.policy_type == policy_type]
    if is_active is not None:
        filtered = [p for p in filtered if p.is_active == is_active]
    if not current_user.is_superadmin:
        filtered = [p for p in filtered if p.org_id == current_user.org_id]

    total = len(filtered)
    start = pagination["skip"]
    end = start + pagination["limit"]

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=filtered[start:end],
    )


# ---------------------------------------------------------------------------
# PUT /api/v1/admin/policies/{id}
# ---------------------------------------------------------------------------

@router.put(
    "/policies/{policy_id}",
    response_model=PolicyResponse,
    dependencies=[require_admin()],
    summary="Update a policy",
)
async def update_policy(
    policy_id: str,
    req: PolicyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PolicyResponse:
    """Update a platform policy's rules, name, or active status."""
    # TODO: query and update actual Policy model
    logger.info(
        "Policy %s updated by %s: %s",
        policy_id,
        current_user.id,
        req.model_dump(exclude_unset=True),
    )

    # Stub: return updated policy
    return PolicyResponse(
        id=policy_id,
        name=req.name or "Updated Policy",
        description=req.description or "Policy description",
        policy_type="escalation",
        rules=req.rules or {"updated": True},
        is_active=req.is_active if req.is_active is not None else True,
        org_id=current_user.org_id,
        created_at=datetime.now(timezone.utc) - timedelta(days=30),
        updated_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# GET /api/v1/admin/eval-results
# ---------------------------------------------------------------------------

@router.get(
    "/eval-results",
    response_model=PaginatedResponse,
    dependencies=[require_admin()],
    summary="Evaluation results",
)
async def get_eval_results(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    metric_name: Optional[str] = Query(None),
    run_id: Optional[str] = Query(None),
) -> PaginatedResponse:
    """
    Retrieve AI evaluation results.

    Metrics include: answer_relevance, citation_accuracy, hallucination_rate,
    response_time_ms, escalation_accuracy.
    """
    # TODO: replace with actual EvalResult model query
    synthetic_results = [
        EvalResultResponse(
            id=f"eval_{i:04d}",
            run_id=run_id or f"run_{i%5:03d}",
            metric_name=metric_name or ["answer_relevance", "citation_accuracy", "hallucination_rate", "response_time_ms"][i % 4],
            score=0.7 + (i % 10) * 0.025,
            details={
                "sample_size": 100 + i * 10,
                "confidence_interval": [0.65, 0.85],
            },
            created_at=datetime.now(timezone.utc) - timedelta(hours=i),
        )
        for i in range(50)
    ]

    if metric_name:
        synthetic_results = [r for r in synthetic_results if r.metric_name == metric_name]
    if run_id:
        synthetic_results = [r for r in synthetic_results if r.run_id == run_id]

    total = len(synthetic_results)
    start = pagination["skip"]
    end = start + pagination["limit"]

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=synthetic_results[start:end],
    )
