"""
CounselBridge Chat API

The main chat interface that orchestrates the AI pipeline:
1. Classify the incoming message
2. Route to appropriate handler (direct answer, drafting, research, escalation)
3. Search relevant documents for citations
4. Generate a response or create an attorney-review item
5. Persist thread and messages
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.exceptions import NotFoundError, AuthorizationError, ValidationError
from counselbridge.models.chat import ChatThread, ChatMessage
from counselbridge.models.review import ReviewItem, ReviewStatus, ReviewPriority
from counselbridge.models.matter import Matter
from counselbridge.models.client import Client
from counselbridge.models.user import User, UserRole

from .deps import (
    get_db,
    get_current_user,
    require_attorney_or_above,
    PaginationDep,
    TenantContext,
    get_tenant_context,
)
from .schemas import (
    ChatMessageCreate,
    ChatMessageResponse,
    ChatThreadResponse,
    ChatSource,
    ClassificationResult,
    ClassificationType,
    RoutingDecision,
    EscalationReason,
    Citation,
    ReviewItemResponse,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


# ---------------------------------------------------------------------------
# AI Pipeline helpers (stubs — wire to actual services)
# ---------------------------------------------------------------------------

async def _classify_message(content: str) -> ClassificationResult:
    """
    Classify the user's message to determine intent and risk.

    In production, this calls the classification model service.
    """
    # TODO: call counselbridge.services.classifier.classify(content)
    # Stub implementation — keyword-based for now
    content_lower = content.lower()

    message_type = ClassificationType.QUESTION
    predicted_escalation = False
    escalation_reasons: List[EscalationReason] = []
    topics: List[str] = []

    if any(w in content_lower for w in ["draft", "write", "prepare", "create document"]):
        message_type = ClassificationType.DRAFTING
    elif any(w in content_lower for w in ["research", "find cases", "precedent", "statute"]):
        message_type = ClassificationType.RESEARCH
    elif any(w in content_lower for w in ["urgent", "critical", "immediately", "deadline"]):
        message_type = ClassificationType.ESCALATION
        predicted_escalation = True
        escalation_reasons.append(EscalationReason.HIGH_RISK)

    if any(w in content_lower for w in ["conflict", "conflicting"]):
        predicted_escalation = True
        escalation_reasons.append(EscalationReason.CONFLICT)

    return ClassificationResult(
        message_type=message_type,
        confidence=0.85,
        topics=topics,
        entities=[],
        predicted_escalation=predicted_escalation,
        escalation_reasons=list(set(escalation_reasons)),
    )


async def _route_message(
    classification: ClassificationResult,
    user: User,
    thread: ChatThread,
) -> RoutingDecision:
    """
    Route the classified message to the appropriate handler.

    Determines whether the message can be answered directly, needs
    drafting, research, or escalation to attorney review.
    """
    route = "direct_answer"
    required_review = classification.predicted_escalation
    reasoning = "Standard question routing"

    if classification.message_type == ClassificationType.ESCALATION:
        route = "escalate"
        required_review = True
        reasoning = f"Escalation triggers: {[r.value for r in classification.escalation_reasons]}"
    elif classification.message_type == ClassificationType.DRAFTING:
        route = "drafting"
        required_review = True
        reasoning = "Drafting requests require attorney review"
    elif classification.message_type == ClassificationType.RESEARCH:
        route = "research"
        reasoning = "Research query — will search document corpus"

    # Org policy check: always review if threshold exceeded
    if classification.confidence < 0.5:
        route = "escalate"
        required_review = True
        reasoning += "; low classification confidence"

    return RoutingDecision(
        route=route,  # type: ignore[arg-type]
        classification=classification,
        reasoning=reasoning,
        estimated_complexity=3 if required_review else 2,
        required_review=required_review,
    )


async def _search_documents(
    query: str,
    org_id: Optional[str],
    matter_id: Optional[str],
    top_k: int = 5,
) -> List[Citation]:
    """
    Semantic search across the document corpus for relevant excerpts.

    Returns ranked citations with scores.
    """
    # TODO: call counselbridge.services.search.semantic_search(query, ...)
    # Stub: return empty list
    return []


async def _generate_response(
    message: str,
    classification: ClassificationResult,
    citations: List[Citation],
    thread_context: List[Dict[str, Any]],
) -> str:
    """
    Generate the AI assistant response using the LLM.

    In production, this calls the generation service with RAG context.
    """
    # TODO: call counselbridge.services.llm.generate(message, context=citations, history=thread_context)
    if classification.message_type == ClassificationType.ESCALATION:
        return (
            "Your request has been flagged for attorney review due to its "
            f"sensitive nature ({', '.join(r.value for r in classification.escalation_reasons)}). "
            "A member of our legal team will review and respond shortly."
        )

    if classification.message_type == ClassificationType.DRAFTING:
        return (
            "I've noted your drafting request. Before I can prepare this document, "
            "an attorney will need to review the specifics. Your request has been "
            "submitted for review."
        )

    if classification.message_type == ClassificationType.RESEARCH:
        return (
            "I've initiated a research query based on your question. "
            f"Here are the most relevant findings from your document library "
            f"({len(citations)} sources consulted)."
        )

    return (
        "Thank you for your question. Based on the available materials, "
        "here is the information you requested."
    )


async def _create_review_item(
    db: AsyncSession,
    thread: ChatThread,
    user_message: ChatMessage,
    routing: RoutingDecision,
    response_text: str,
) -> Optional[ReviewItem]:
    """Create an attorney review item when escalation is required."""
    if not routing.required_review:
        return None

    review = ReviewItem(
        id=str(uuid.uuid4()),
        thread_id=thread.id,
        message_id=user_message.id,
        status=ReviewStatus.PENDING,
        priority=ReviewPriority.HIGH
        if EscalationReason.HIGH_RISK in routing.classification.escalation_reasons
        else ReviewPriority.MEDIUM,
        classification_type=routing.classification.message_type.value,
        original_content=user_message.content,
        suggested_response=response_text,
        escalation_reasons=[r.value for r in routing.classification.escalation_reasons],
        org_id=thread.org_id,
    )
    db.add(review)
    await db.flush()
    return review


# ---------------------------------------------------------------------------
# POST /api/v1/chat/message — main orchestration endpoint
# ---------------------------------------------------------------------------

@router.post(
    "/message",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a chat message and receive AI response",
)
async def send_message(
    req: ChatMessageCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: TenantContext = Depends(get_tenant_context),
) -> ChatMessageResponse:
    """
    Main chat endpoint — orchestrates the full AI pipeline.

    **Pipeline steps:**
    1. Classify the incoming message (intent + risk)
    2. Route to the appropriate handler
    3. Search documents for relevant citations (RAG)
    4. Generate a response (or prepare escalation)
    5. Persist everything, create review item if needed

    Returns either:
    - A direct AI answer with citations
    - An escalation confirmation with a review_item_id
    """
    # Resolve or create thread
    if req.thread_id:
        thread_result = await db.execute(
            select(ChatThread).where(
                ChatThread.id == req.thread_id,
                ChatThread.deleted_at.is_(None),
            )
        )
        thread: Optional[ChatThread] = thread_result.scalar_one_or_none()
        if thread is None:
            raise NotFoundError(f"Thread '{req.thread_id}' not found")
        if str(thread.user_id) != str(current_user.id):
            raise AuthorizationError("Thread does not belong to you")
    else:
        thread = ChatThread(
            id=str(uuid.uuid4()),
            title=req.content[:80] + "..." if len(req.content) > 80 else req.content,
            matter_id=req.matter_id,
            client_id=req.client_id,
            user_id=current_user.id,
            org_id=current_user.org_id,
            status="active",
        )
        db.add(thread)
        await db.flush()

    # Validate matter/client linkage
    if req.matter_id:
        matter = await db.get(Matter, req.matter_id)
        if matter is None or matter.deleted_at is not None:
            raise NotFoundError(f"Matter '{req.matter_id}' not found")

    # 1. Persist user message
    user_msg = ChatMessage(
        id=str(uuid.uuid4()),
        thread_id=thread.id,
        source=ChatSource.USER.value,
        content=req.content,
        org_id=current_user.org_id,
    )
    db.add(user_msg)
    await db.flush()

    # 2. Classify
    classification = await _classify_message(req.content)
    logger.debug(
        "Message %s classified as %s (confidence=%.2f)",
        user_msg.id,
        classification.message_type.value,
        classification.confidence,
    )

    # 3. Route
    routing = await _route_message(classification, current_user, thread)
    logger.debug(
        "Message %s routed to %s (review_required=%s)",
        user_msg.id,
        routing.route,
        routing.required_review,
    )

    # 4. Search for citations (RAG)
    citations: List[Citation] = []
    if routing.route in ("direct_answer", "research"):
        citations = await _search_documents(
            query=req.content,
            org_id=current_user.org_id,
            matter_id=req.matter_id or thread.matter_id,
            top_k=5,
        )

    # 5. Generate response
    # Build thread context (last N messages)
    history_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(10)
    )
    history = [
        {"source": m.source, "content": m.content}
        for m in reversed(history_result.scalars().all())
    ]

    response_text = await _generate_response(
        message=req.content,
        classification=classification,
        citations=citations,
        thread_context=history,
    )

    # 6. Create review item if escalation required
    review_item = await _create_review_item(
        db, thread, user_msg, routing, response_text
    )

    # 7. Persist assistant message
    assistant_msg = ChatMessage(
        id=str(uuid.uuid4()),
        thread_id=thread.id,
        source=ChatSource.ASSISTANT.value,
        content=response_text,
        citations=[c.model_dump() for c in citations],
        classification=classification.model_dump(),
        routing=routing.model_dump(),
        requires_review=routing.required_review,
        review_item_id=review_item.id if review_item else None,
        org_id=current_user.org_id,
    )
    db.add(assistant_msg)

    # Update thread
    thread.updated_at = datetime.now(timezone.utc)
    thread.message_count = (
        await db.execute(
            select(func.count()).select_from(
                select(ChatMessage).where(ChatMessage.thread_id == thread.id).subquery()
            )
        )
    ).scalar() or 0
    if review_item:
        thread.requires_review = True
    db.add(thread)

    await db.flush()

    # TODO: emit audit event
    logger.info(
        "Chat message processed: thread=%s msg=%s route=%s review=%s",
        thread.id,
        user_msg.id,
        routing.route,
        review_item.id if review_item else None,
    )

    return ChatMessageResponse.model_validate(assistant_msg)


# ---------------------------------------------------------------------------
# GET /api/v1/chat/threads
# ---------------------------------------------------------------------------

@router.get(
    "/threads",
    response_model=PaginatedResponse,
    summary="List chat threads",
)
async def list_threads(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    matter_id: Optional[str] = Query(None),
    client_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
) -> PaginatedResponse:
    """List chat threads for the current user. Admins can see all org threads."""
    stmt = select(ChatThread).where(ChatThread.deleted_at.is_(None))

    if not current_user.is_superadmin:
        if current_user.is_admin:
            stmt = stmt.where(ChatThread.org_id == current_user.org_id)
        else:
            stmt = stmt.where(ChatThread.user_id == current_user.id)

    if matter_id:
        stmt = stmt.where(ChatThread.matter_id == matter_id)
    if client_id:
        stmt = stmt.where(ChatThread.client_id == client_id)
    if status:
        stmt = stmt.where(ChatThread.status == status)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        stmt.order_by(ChatThread.updated_at.desc())
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    threads = result.scalars().all()

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[ChatThreadResponse.model_validate(t) for t in threads],
    )


# ---------------------------------------------------------------------------
# GET /api/v1/chat/threads/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/threads/{thread_id}",
    response_model=ChatThreadResponse,
    summary="Get a thread with all messages",
)
async def get_thread(
    thread_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatThreadResponse:
    """Retrieve a chat thread with all its messages."""
    thread = await db.get(ChatThread, thread_id)
    if thread is None or thread.deleted_at is not None:
        raise NotFoundError("Thread not found")

    # Authorization
    is_owner = str(thread.user_id) == str(current_user.id)
    is_admin = current_user.is_admin or current_user.is_superadmin
    if not (is_owner or is_admin):
        raise AuthorizationError("Access denied for this thread")
    if is_admin and not current_user.is_superadmin:
        if str(thread.org_id) != str(current_user.org_id):
            raise AuthorizationError("Thread is outside your organization")

    # Load messages
    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at)
    )
    messages = msg_result.scalars().all()

    resp = ChatThreadResponse.model_validate(thread)
    resp.messages = [ChatMessageResponse.model_validate(m) for m in messages]
    return resp


# ---------------------------------------------------------------------------
# GET /api/v1/chat/threads/{id}/status
# ---------------------------------------------------------------------------

@router.get(
    "/threads/{thread_id}/status",
    response_model=Dict[str, Any],
    summary="Get review status for a thread",
)
async def get_thread_status(
    thread_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Check the review status of a thread.

    Returns:
        - review_pending: bool
        - review_items: list of pending review item IDs
        - last_message_at: ISO timestamp
    """
    thread = await db.get(ChatThread, thread_id)
    if thread is None or thread.deleted_at is not None:
        raise NotFoundError("Thread not found")

    is_owner = str(thread.user_id) == str(current_user.id)
    is_admin = current_user.is_admin or current_user.is_superadmin
    if not (is_owner or is_admin):
        raise AuthorizationError("Access denied for this thread")

    # Count pending review items
    from counselbridge.models.review import ReviewItem as ReviewItemModel, ReviewStatus

    pending_stmt = select(ReviewItemModel).where(
        ReviewItemModel.thread_id == thread_id,
        ReviewItemModel.status == ReviewStatus.PENDING,
    )
    pending_result = await db.execute(pending_stmt)
    pending_items = pending_result.scalars().all()

    return {
        "thread_id": thread_id,
        "review_pending": len(pending_items) > 0,
        "review_item_ids": [item.id for item in pending_items],
        "total_pending": len(pending_items),
        "last_updated": thread.updated_at.isoformat() if thread.updated_at else None,
        "status": thread.status,
    }
