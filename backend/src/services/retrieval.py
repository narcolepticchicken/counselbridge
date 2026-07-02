"""
CounselBridge AI — Document Retrieval Service

Provides hybrid document retrieval using pgvector similarity search and
PostgreSQL full-text search (FTS), with result deduplication and ranking.

This is the core retrieval layer that feeds into the RAG pipeline.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

from services.embedding import EmbeddingService, get_embedding_service

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://counselbridge:password@localhost:5432/counselbridge",
)

# Hybrid search weights
_VECTOR_WEIGHT = float(os.environ.get("RETRIEVAL_VECTOR_WEIGHT", "0.6"))
_FTS_WEIGHT = float(os.environ.get("RETRIEVAL_FTS_WEIGHT", "0.4"))

# RRF fusion parameter
_RRF_K = int(os.environ.get("RETRIEVAL_RRF_K", "60"))


@dataclass
class RetrievalResult:
    """A single retrieved document with scores and metadata."""

    document_id: str
    chunk_id: str
    title: str
    content: str
    source_document: str
    doc_type: Optional[str] = None
    page: Optional[int] = None
    section: Optional[str] = None
    vector_score: Optional[float] = None
    fts_score: Optional[float] = None
    rrf_score: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class RetrievalError(Exception):
    """Raised when document retrieval fails."""

    pass


# ── Retrieval Service ──────────────────────────────────────────────────────


class RetrievalService:
    """Hybrid document retrieval using pgvector + PostgreSQL FTS.

    Combines semantic similarity search with keyword-based full-text search,
    fuses results using Reciprocal Rank Fusion (RRF), and deduplicates.
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
        embedding_service: Optional[EmbeddingService] = None,
        vector_weight: float = _VECTOR_WEIGHT,
        fts_weight: float = _FTS_WEIGHT,
        rrf_k: int = _RRF_K,
    ) -> None:
        """Initialize the retrieval service.

        Args:
            database_url: PostgreSQL connection string.
            embedding_service: EmbeddingService instance.
            vector_weight: Weight for vector similarity in hybrid scoring.
            fts_weight: Weight for FTS in hybrid scoring.
            rrf_k: RRF fusion parameter (default 60).
        """
        self.database_url = database_url or _DATABASE_URL
        self.embedding_service = embedding_service or get_embedding_service()
        self.vector_weight = vector_weight
        self.fts_weight = fts_weight
        self.rrf_k = rrf_k

        logger.info(
            "RetrievalService initialized: vector_weight=%.2f, fts_weight=%.2f, rrf_k=%d",
            vector_weight,
            fts_weight,
            rrf_k,
        )

    # ── Public API ─────────────────────────────────────────────────────────

    async def get_relevant_documents(
        self,
        query: str,
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = 10,
        doc_type: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        author: Optional[str] = None,
    ) -> List[RetrievalResult]:
        """Retrieve relevant documents using hybrid search.

        Performs both vector similarity search and full-text search, then
        fuses results using Reciprocal Rank Fusion.

        Args:
            query: User query text.
            client_id: Client/entity identifier for access control.
            matter_id: Optional matter filter.
            top_k: Number of results to return.
            doc_type: Optional document type filter.
            date_from: Optional date filter (ISO 8601).
            date_to: Optional date filter (ISO 8601).
            author: Optional author filter.

        Returns:
            List of RetrievalResult objects ranked by relevance.

        Raises:
            RetrievalError: If retrieval fails.
        """
        logger.info(
            "Retrieving documents: query_len=%d, client=%s, matter=%s, top_k=%d",
            len(query),
            client_id,
            matter_id,
            top_k,
        )

        try:
            # Generate query embedding
            query_embedding = await self.embedding_service.generate_embedding(query)

            # Build metadata filters
            filters = self._build_filters(
                client_id=client_id,
                matter_id=matter_id,
                doc_type=doc_type,
                date_from=date_from,
                date_to=date_to,
                author=author,
            )

            # Run both searches concurrently
            vector_results, fts_results = await asyncio.gather(
                self._vector_search(query_embedding, filters, top_k * 2),
                self._fts_search(query, filters, top_k * 2),
            )

            # Fuse and rank
            fused = self._rrf_fusion(vector_results, fts_results, top_k)

            logger.info(
                "Retrieval complete: vector_hits=%d, fts_hits=%d, fused=%d",
                len(vector_results),
                len(fts_results),
                len(fused),
            )
            return fused

        except Exception as exc:
            logger.error("Document retrieval failed: %s", exc)
            raise RetrievalError(f"Document retrieval failed: {exc}") from exc

    async def get_relevant_documents_sync(
        self,
        query: str,
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = 10,
        **filters: Any,
    ) -> List[RetrievalResult]:
        """Synchronous wrapper for get_relevant_documents."""
        import asyncio

        return asyncio.run(
            self.get_relevant_documents(query, client_id, matter_id, top_k, **filters)
        )

    async def similarity_search(
        self,
        query_embedding: List[float],
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = 10,
    ) -> List[RetrievalResult]:
        """Pure vector similarity search via pgvector.

        Args:
            query_embedding: Pre-computed embedding vector.
            client_id: Client identifier.
            matter_id: Optional matter filter.
            top_k: Number of results.

        Returns:
            List of RetrievalResult objects.
        """
        filters = self._build_filters(client_id=client_id, matter_id=matter_id)
        return await self._vector_search(query_embedding, filters, top_k)

    async def fulltext_search(
        self,
        query: str,
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = 10,
    ) -> List[RetrievalResult]:
        """Pure full-text search via PostgreSQL FTS.

        Args:
            query: Search query text.
            client_id: Client identifier.
            matter_id: Optional matter filter.
            top_k: Number of results.

        Returns:
            List of RetrievalResult objects.
        """
        filters = self._build_filters(client_id=client_id, matter_id=matter_id)
        return await self._fts_search(query, filters, top_k)

    # ── Internal Search Methods ────────────────────────────────────────────

    async def _vector_search(
        self,
        query_embedding: List[float],
        filters: Dict[str, Any],
        top_k: int,
    ) -> List[RetrievalResult]:
        """Execute pgvector similarity search."""
        conn = await asyncpg.connect(self.database_url)
        try:
            # Build WHERE clause
            where_parts = ["client_id = $2", "is_indexed = true"]
            params: List[Any] = [query_embedding, filters["client_id"]]
            param_idx = 3

            if filters.get("matter_id"):
                where_parts.append(f"matter_id = ${param_idx}")
                params.append(filters["matter_id"])
                param_idx += 1

            if filters.get("doc_type"):
                where_parts.append(f"doc_type = ${param_idx}")
                params.append(filters["doc_type"])
                param_idx += 1

            if filters.get("date_from"):
                where_parts.append(f"date_created >= ${param_idx}")
                params.append(filters["date_from"])
                param_idx += 1

            if filters.get("date_to"):
                where_parts.append(f"date_created <= ${param_idx}")
                params.append(filters["date_to"])
                param_idx += 1

            if filters.get("author"):
                where_parts.append(f"author ILIKE ${param_idx}")
                params.append(f"%{filters['author']}%")
                param_idx += 1

            where_clause = " AND ".join(where_parts)

            query_sql = f"""
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id,
                    dc.content,
                    dc.page_number,
                    dc.section_heading,
                    dc.metadata,
                    d.title,
                    d.source_path,
                    d.doc_type,
                    d.author,
                    1 - (dc.embedding <=> $1::vector) AS similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE {where_clause}
                ORDER BY dc.embedding <=> $1::vector
                LIMIT ${param_idx}
            """
            params.append(top_k)

            rows = await conn.fetch(query_sql, *params)

            results = []
            for row in rows:
                results.append(
                    RetrievalResult(
                        document_id=str(row["document_id"]),
                        chunk_id=str(row["chunk_id"]),
                        title=row["title"] or "Untitled",
                        content=row["content"],
                        source_document=row["source_path"] or "",
                        doc_type=row["doc_type"],
                        page=row["page_number"],
                        section=row["section_heading"],
                        vector_score=float(row["similarity_score"]),
                        metadata=dict(row["metadata"]) if row["metadata"] else {},
                    )
                )

            return results

        finally:
            await conn.close()

    async def _fts_search(
        self,
        query: str,
        filters: Dict[str, Any],
        top_k: int,
    ) -> List[RetrievalResult]:
        """Execute PostgreSQL full-text search."""
        conn = await asyncpg.connect(self.database_url)
        try:
            # Build WHERE clause
            where_parts = ["d.client_id = $1", "dc.is_indexed = true"]
            params: List[Any] = [filters["client_id"]]
            param_idx = 2

            if filters.get("matter_id"):
                where_parts.append(f"d.matter_id = ${param_idx}")
                params.append(filters["matter_id"])
                param_idx += 1

            if filters.get("doc_type"):
                where_parts.append(f"d.doc_type = ${param_idx}")
                params.append(filters["doc_type"])
                param_idx += 1

            if filters.get("date_from"):
                where_parts.append(f"d.date_created >= ${param_idx}")
                params.append(filters["date_from"])
                param_idx += 1

            if filters.get("date_to"):
                where_parts.append(f"d.date_created <= ${param_idx}")
                params.append(filters["date_to"])
                param_idx += 1

            if filters.get("author"):
                where_parts.append(f"d.author ILIKE ${param_idx}")
                params.append(f"%{filters['author']}%")
                param_idx += 1

            where_clause = " AND ".join(where_parts)

            # Convert query to tsquery
            tsquery = " & ".join(query.split())

            query_sql = f"""
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id,
                    dc.content,
                    dc.page_number,
                    dc.section_heading,
                    dc.metadata,
                    d.title,
                    d.source_path,
                    d.doc_type,
                    d.author,
                    ts_rank(dc.search_vector, plainto_tsquery('english', ${param_idx})) AS rank_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE {where_clause}
                  AND dc.search_vector @@ plainto_tsquery('english', ${param_idx})
                ORDER BY rank_score DESC
                LIMIT ${param_idx + 1}
            """
            params.extend([query, tsquery, top_k])

            rows = await conn.fetch(query_sql, *params)

            results = []
            for row in rows:
                results.append(
                    RetrievalResult(
                        document_id=str(row["document_id"]),
                        chunk_id=str(row["chunk_id"]),
                        title=row["title"] or "Untitled",
                        content=row["content"],
                        source_document=row["source_path"] or "",
                        doc_type=row["doc_type"],
                        page=row["page_number"],
                        section=row["section_heading"],
                        fts_score=float(row["rank_score"]),
                        metadata=dict(row["metadata"]) if row["metadata"] else {},
                    )
                )

            return results

        finally:
            await conn.close()

    # ── RRF Fusion ─────────────────────────────────────────────────────────

    def _rrf_fusion(
        self,
        vector_results: List[RetrievalResult],
        fts_results: List[RetrievalResult],
        top_k: int,
    ) -> List[RetrievalResult]:
        """Fuse vector and FTS results using Reciprocal Rank Fusion.

        RRF score = sum(1 / (k + rank)) for each list the item appears in.
        Higher RRF score = better overall ranking.

        Args:
            vector_results: Results from vector similarity search.
            fts_results: Results from full-text search.
            top_k: Number of final results to return.

        Returns:
            Fused and ranked list of RetrievalResult.
        """
        # Build a map of chunk_id -> result and collect RRF scores
        result_map: Dict[str, RetrievalResult] = {}
        rrf_scores: Dict[str, float] = {}

        # Process vector results
        for rank, result in enumerate(vector_results):
            key = result.chunk_id
            if key not in result_map:
                result_map[key] = result
                rrf_scores[key] = 0.0
            rrf_scores[key] += self.vector_weight * (1.0 / (self.rrf_k + rank + 1))

        # Process FTS results
        for rank, result in enumerate(fts_results):
            key = result.chunk_id
            if key not in result_map:
                result_map[key] = result
                rrf_scores[key] = 0.0
            # Merge FTS score into existing result
            existing = result_map[key]
            existing.fts_score = result.fts_score
            rrf_scores[key] += self.fts_weight * (1.0 / (self.rrf_k + rank + 1))

        # Set RRF scores on results
        for key, result in result_map.items():
            result.rrf_score = rrf_scores[key]

        # Sort by RRF score descending
        fused = sorted(result_map.values(), key=lambda r: r.rrf_score or 0, reverse=True)

        return fused[:top_k]

    # ── Utility ────────────────────────────────────────────────────────────

    def _build_filters(self, **kwargs: Any) -> Dict[str, Any]:
        """Build a filter dict from keyword arguments."""
        return {k: v for k, v in kwargs.items() if v is not None}


# ── Singleton ──────────────────────────────────────────────────────────────

_retrieval_service: Optional[RetrievalService] = None


def get_retrieval_service() -> RetrievalService:
    """Get or create the singleton RetrievalService.

    Returns:
        RetrievalService instance.
    """
    global _retrieval_service
    if _retrieval_service is None:
        _retrieval_service = RetrievalService()
    return _retrieval_service


def reset_retrieval_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _retrieval_service
    _retrieval_service = None


# Import asyncio at module level for the retrieval service
import asyncio  # noqa: E402
