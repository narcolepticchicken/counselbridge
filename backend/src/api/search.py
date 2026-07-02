"""
CounselBridge Search API

Semantic search across the document corpus with citations.
Uses vector similarity search to find relevant document chunks.
"""

from __future__ import annotations

import logging
import time
from typing import Optional, List, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.exceptions import NotFoundError, AuthorizationError, ValidationError
from counselbridge.models.document import Document
from counselbridge.models.matter import Matter
from counselbridge.models.user import User, UserRole

from .deps import (
    get_db,
    get_current_user,
    PaginationDep,
)
from .schemas import (
    SearchRequest,
    SearchResponse,
    SearchResultItem,
    SearchSuggestion,
    DocumentType,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/search", tags=["search"])


# ---------------------------------------------------------------------------
# Semantic search helper (stub — wire to actual vector DB)
# ---------------------------------------------------------------------------

async def _semantic_search(
    query: str,
    org_id: Optional[str],
    matter_id: Optional[str],
    client_id: Optional[str],
    document_type: Optional[str],
    top_k: int,
    filters: Dict[str, Any],
) -> List[SearchResultItem]:
    """
    Perform semantic (vector) search across indexed document chunks.

    In production, this calls the embedding service and queries the
    vector database (e.g., pgvector, Pinecone, Weaviate).
    """
    # TODO: integrate with counselbridge.services.embeddings and vector store
    # Example pseudo-flow:
    #   1. Embed query via embedding model
    #   2. Search vector index with org_id/matter_id filters
    #   3. Return top_k chunks with scores

    # Stub: return empty results
    return []


async def _keyword_search(
    query: str,
    org_id: Optional[str],
    matter_id: Optional[str],
    top_k: int,
    db: AsyncSession,
) -> List[SearchResultItem]:
    """
    Fallback keyword search across document titles and metadata.
    """
    stmt = select(Document).where(
        Document.deleted_at.is_(None),
        Document.status == "indexed",
    )
    if org_id:
        stmt = stmt.where(Document.org_id == org_id)
    if matter_id:
        stmt = stmt.where(Document.matter_id == matter_id)

    # Text search on title
    search_pattern = f"%{query}%"
    stmt = stmt.where(Document.title.ilike(search_pattern))
    stmt = stmt.limit(top_k)

    result = await db.execute(stmt)
    docs = result.scalars().all()

    items = []
    for doc in docs:
        items.append(
            SearchResultItem(
                document_id=doc.id,
                document_title=doc.title,
                chunk_index=0,
                score=0.5,  # placeholder score
                excerpt=f"Document: {doc.title}",
                metadata={
                    "document_type": doc.document_type,
                    "matter_id": doc.matter_id,
                    "client_id": doc.client_id,
                },
            )
        )
    return items


# ---------------------------------------------------------------------------
# POST /api/v1/search
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=SearchResponse,
    summary="Semantic search with citations",
)
async def search(
    req: SearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SearchResponse:
    """
    Perform semantic search across the document corpus.

    **Pipeline:**
    1. Validate query and permissions
    2. Perform vector similarity search (primary)
    3. Fall back to keyword search if no vector results
    4. Return ranked results with citation excerpts

    Results include document excerpts, relevance scores, and metadata
    for attribution in AI-generated responses.
    """
    # Validate matter access if matter_id provided
    if req.matter_id:
        matter = await db.get(Matter, req.matter_id)
        if matter is None or matter.deleted_at is not None:
            raise NotFoundError(f"Matter '{req.matter_id}' not found")
        if not current_user.is_superadmin and str(matter.org_id) != str(current_user.org_id):
            raise AuthorizationError("Matter does not belong to your organization")

    org_id = None if current_user.is_superadmin else current_user.org_id
    start_time = time.perf_counter()

    # Primary: semantic search
    results = await _semantic_search(
        query=req.query,
        org_id=org_id,
        matter_id=req.matter_id,
        client_id=req.client_id,
        document_type=req.document_type.value if req.document_type else None,
        top_k=req.top_k,
        filters=req.filters,
    )

    # Fallback: keyword search if semantic returned nothing
    if not results:
        results = await _keyword_search(
            query=req.query,
            org_id=org_id,
            matter_id=req.matter_id,
            top_k=req.top_k,
            db=db,
        )

    elapsed_ms = (time.perf_counter() - start_time) * 1000

    logger.info(
        "Search query='%s' org=%s matter=%s returned %d results in %.1fms",
        req.query[:50],
        org_id,
        req.matter_id,
        len(results),
        elapsed_ms,
    )

    return SearchResponse(
        query=req.query,
        results=results,
        total_results=len(results),
        search_time_ms=round(elapsed_ms, 2),
    )


# ---------------------------------------------------------------------------
# GET /api/v1/search/suggest
# ---------------------------------------------------------------------------

@router.get(
    "/suggest",
    response_model=SearchSuggestion,
    summary="Query suggestions",
)
async def search_suggestions(
    q: str = Query(..., min_length=1, max_length=200, description="Partial query text"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SearchSuggestion:
    """
    Return search query suggestions based on partial input.

    Suggestions are drawn from:
    - Previous successful searches
    - Document titles and metadata
    - Common legal query patterns
    """
    if len(q) < 2:
        return SearchSuggestion(suggestions=[])

    # TODO: integrate with suggestion index (Redis, Elasticsearch suggesters)
    # Stub: generate suggestions based on query prefix
    suggestions = []

    # Common legal query completions
    completions = [
        "breach of contract",
        "employment agreement",
        "non-disclosure agreement",
        "intellectual property",
        "limitation of liability",
        "termination clause",
        "indemnification",
        "governing law",
        "force majeure",
        "confidentiality",
        "dispute resolution",
        "warranty disclaimer",
        "assignment clause",
        "non-compete agreement",
        "severability clause",
    ]

    q_lower = q.lower()
    for completion in completions:
        if completion.startswith(q_lower) or q_lower in completion:
            suggestions.append(completion)

    # Also search document titles for matches
    org_id = None if current_user.is_superadmin else current_user.org_id
    pattern = f"%{q}%"
    stmt = (
        select(Document.title)
        .where(Document.deleted_at.is_(None), Document.title.ilike(pattern))
        .limit(5)
    )
    if org_id:
        stmt = stmt.where(Document.org_id == org_id)

    result = await db.execute(stmt)
    for row in result.all():
        title = row[0]
        if title not in suggestions:
            suggestions.append(title)

    return SearchSuggestion(suggestions=suggestions[:10])
