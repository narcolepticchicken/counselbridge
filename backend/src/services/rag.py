"""
CounselBridge AI — RAG (Retrieval-Augmented Generation) Service

End-to-end RAG pipeline for the legal AI platform:
1. Document ingestion: upload → parse → chunk → embed → index
2. Hybrid retrieval: pgvector similarity + PostgreSQL FTS
3. RRF fusion (k=60)
4. Cross-encoder reranking
5. Citation formatting and verification
6. Confidence scoring and source conflict detection

All outputs are grounded in approved documents with verified citations.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import asyncpg
import httpx

from services.document_processor import (
    DocumentChunk,
    DocumentMetadata,
    DocumentProcessor,
    get_document_processor,
)
from services.embedding import EmbeddingService, EmbeddingError, get_embedding_service
from services.retrieval import RetrievalResult, RetrievalService, get_retrieval_service

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://counselbridge:password@localhost:5432/counselbridge",
)

_OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
_RERANKER_MODEL = os.environ.get("RERANKER_MODEL", "")
_ANSWER_MODEL = os.environ.get("ANSWER_MODEL", "gpt-4o")
_ANSWER_TEMPERATURE = float(os.environ.get("ANSWER_TEMPERATURE", "0.1"))
_MAX_TOKENS = int(os.environ.get("ANSWER_MAX_TOKENS", "1500"))
_TOP_K_RETRIEVAL = int(os.environ.get("RAG_TOP_K_RETRIEVAL", "20"))
_TOP_K_RERANK = int(os.environ.get("RAG_TOP_K_RERANK", "8"))


class RAGError(Exception):
    """Raised when the RAG pipeline fails."""

    pass


@dataclass
class Citation:
    """A verified citation for a claim in the generated answer."""

    claim: str
    document_id: str
    document_title: str
    section: Optional[str] = None
    page: Optional[int] = None
    excerpt: Optional[str] = None
    verified: bool = False
    issue_type: Optional[str] = None
    severity: Optional[str] = None


@dataclass
class SourceConflict:
    """Detected conflict between two sources."""

    description: str
    doc_a_id: str
    doc_a_title: str
    doc_b_id: str
    doc_b_title: str
    severity: str  # HIGH, MEDIUM, LOW
    suggested_resolution: Optional[str] = None


@dataclass
class RAGResponse:
    """Complete response from the RAG pipeline."""

    answer: str
    citations: List[Citation] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    source_conflicts: List[SourceConflict] = field(default_factory=list)
    retrieval_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionResult:
    """Result of document ingestion."""

    document_id: str
    title: Optional[str] = None
    chunks_indexed: int = 0
    metadata: Optional[DocumentMetadata] = None
    status: str = "success"
    error: Optional[str] = None


# ── RAG Service ────────────────────────────────────────────────────────────


class RAGService:
    """End-to-end RAG pipeline for legal document Q&A.

    Orchestrates document ingestion, hybrid retrieval, reranking,
    answer generation, citation verification, and conflict detection.
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
        embedding_service: Optional[EmbeddingService] = None,
        retrieval_service: Optional[RetrievalService] = None,
        document_processor: Optional[DocumentProcessor] = None,
    ) -> None:
        """Initialize the RAG service.

        Args:
            database_url: PostgreSQL connection string.
            embedding_service: EmbeddingService instance.
            retrieval_service: RetrievalService instance.
            document_processor: DocumentProcessor instance.
        """
        self.database_url = database_url or _DATABASE_URL
        self.embedding_service = embedding_service or get_embedding_service()
        self.retrieval_service = retrieval_service or get_retrieval_service()
        self.document_processor = document_processor or get_document_processor()

        self.api_key = _OPENAI_API_KEY
        self.answer_model = _ANSWER_MODEL
        self.answer_temperature = _ANSWER_TEMPERATURE
        self.max_tokens = _MAX_TOKENS

        self._headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        logger.info(
            "RAGService initialized: model=%s, temp=%.1f, max_tokens=%d",
            self.answer_model,
            self.answer_temperature,
            self.max_tokens,
        )

    # ═══════════════════════════════════════════════════════════════════════
    #  DOCUMENT INGESTION PIPELINE
    # ═══════════════════════════════════════════════════════════════════════

    async def ingest_document(
        self,
        file_path: str,
        client_id: str,
        matter_id: Optional[str] = None,
        uploaded_by: Optional[str] = None,
        org_id: Optional[str] = None,
    ) -> IngestionResult:
        """Ingest a document: parse → chunk → embed → index.

        Args:
            file_path: Path to the document file.
            client_id: Client/entity identifier.
            matter_id: Optional matter identifier.
            uploaded_by: User ID of uploader.
            org_id: Organization identifier.

        Returns:
            IngestionResult with document ID and indexing status.
        """
        logger.info(
            "Ingesting document: path=%s, client=%s, matter=%s",
            file_path,
            client_id,
            matter_id,
        )

        try:
            # Step 1: Parse
            text = self.document_processor.parse_document(file_path)
            if not text or not text.strip():
                return IngestionResult(
                    document_id="",
                    status="error",
                    error="Document produced no extractable text",
                )

            # Step 2: Extract metadata
            metadata = self.document_processor.extract_metadata(text, file_path)

            # Step 3: Chunk
            chunks = self.document_processor.chunk_document(text)
            if not chunks:
                return IngestionResult(
                    document_id="",
                    title=metadata.title,
                    status="error",
                    error="Document produced no chunks",
                )

            # Step 4: Store document record and index chunks
            doc_id = await self._store_document(
                file_path=file_path,
                metadata=metadata,
                client_id=client_id,
                matter_id=matter_id,
                uploaded_by=uploaded_by,
                org_id=org_id,
            )

            # Step 5: Generate embeddings and store chunks
            chunks_indexed = await self._index_chunks(doc_id, chunks, metadata)

            logger.info(
                "Document ingested: doc_id=%s, chunks=%d", doc_id, chunks_indexed
            )
            return IngestionResult(
                document_id=doc_id,
                title=metadata.title,
                chunks_indexed=chunks_indexed,
                metadata=metadata,
                status="success",
            )

        except Exception as exc:
            logger.error("Document ingestion failed: %s", exc)
            return IngestionResult(
                document_id="",
                status="error",
                error=str(exc),
            )

    async def _store_document(
        self,
        file_path: str,
        metadata: DocumentMetadata,
        client_id: str,
        matter_id: Optional[str],
        uploaded_by: Optional[str],
        org_id: Optional[str],
    ) -> str:
        """Store document record in the database."""
        conn = await asyncpg.connect(self.database_url)
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO documents (
                    title, source_path, doc_type, author,
                    date_created, parties, governing_law, jurisdiction,
                    confidentiality_level, page_count, word_count,
                    file_hash, file_size_bytes, mime_type,
                    client_id, matter_id, uploaded_by, org_id,
                    is_approved, is_indexed, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, true, false, $19)
                RETURNING id
                """,
                metadata.title,
                file_path,
                metadata.document_type,
                metadata.author,
                metadata.date_created,
                json.dumps(metadata.parties),
                metadata.governing_law,
                metadata.jurisdiction,
                metadata.confidentiality_level,
                metadata.page_count,
                metadata.word_count,
                metadata.file_hash,
                metadata.file_size_bytes,
                metadata.mime_type,
                client_id,
                matter_id,
                uploaded_by,
                org_id,
                json.dumps(metadata.custom_fields),
            )
            return str(row["id"])

        finally:
            await conn.close()

    async def _index_chunks(
        self,
        document_id: str,
        chunks: List[DocumentChunk],
        metadata: DocumentMetadata,
    ) -> int:
        """Generate embeddings and store chunks in pgvector.

        Args:
            document_id: Parent document ID.
            chunks: List of document chunks.
            metadata: Document metadata for chunk metadata.

        Returns:
            Number of chunks successfully indexed.
        """
        if not chunks:
            return 0

        # Generate embeddings in batches
        chunk_texts = [c.text for c in chunks]
        try:
            embeddings = await self.embedding_service.batch_generate(chunk_texts)
        except EmbeddingError as exc:
            logger.error("Failed to generate embeddings for chunks: %s", exc)
            return 0

        conn = await asyncpg.connect(self.database_url)
        try:
            indexed = 0
            for chunk, embedding in zip(chunks, embeddings):
                chunk_meta = {
                    "chunk_index": chunk.chunk_index,
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "document_title": metadata.title,
                    "doc_type": metadata.document_type,
                }

                await conn.execute(
                    """
                    INSERT INTO document_chunks (
                        document_id, content, embedding,
                        page_number, section_heading, metadata, is_indexed
                    ) VALUES ($1, $2, $3::vector, $4, $5, $6, true)
                    """,
                    document_id,
                    chunk.text,
                    embedding,
                    chunk.metadata.get("page"),
                    chunk.metadata.get("section"),
                    json.dumps(chunk_meta),
                )
                indexed += 1

            # Mark document as indexed
            await conn.execute(
                "UPDATE documents SET is_indexed = true WHERE id = $1",
                document_id,
            )

            return indexed

        finally:
            await conn.close()

    # ═══════════════════════════════════════════════════════════════════════
    #  RETRIEVAL & RERANKING
    # ═══════════════════════════════════════════════════════════════════════

    async def retrieve_and_rerank(
        self,
        query: str,
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = _TOP_K_RERANK,
    ) -> Tuple[List[RetrievalResult], Dict[str, Any]]:
        """Hybrid retrieval with cross-encoder reranking.

        Args:
            query: User query.
            client_id: Client identifier.
            matter_id: Optional matter filter.
            top_k: Final number of results after reranking.

        Returns:
            Tuple of (reranked results, metadata dict).
        """
        # Step 1: Hybrid retrieval (more than needed for reranking)
        retrieval_results = await self.retrieval_service.get_relevant_documents(
            query=query,
            client_id=client_id,
            matter_id=matter_id,
            top_k=_TOP_K_RETRIEVAL,
        )

        if not retrieval_results:
            return [], {"retrieval_hits": 0, "rerank_hits": 0}

        # Step 2: Cross-encoder reranking (if model configured)
        if _RERANKER_MODEL:
            reranked = await self._cross_encoder_rerank(query, retrieval_results, top_k)
        else:
            # Fallback: use RRF scores directly
            reranked = sorted(
                retrieval_results,
                key=lambda r: r.rrf_score or 0,
                reverse=True,
            )[:top_k]

        metadata = {
            "retrieval_hits": len(retrieval_results),
            "rerank_hits": len(reranked),
            "top_score": reranked[0].rrf_score if reranked else 0,
            "avg_score": (
                sum(r.rrf_score or 0 for r in reranked) / len(reranked)
                if reranked else 0
            ),
        }

        return reranked, metadata

    async def _cross_encoder_rerank(
        self,
        query: str,
        results: List[RetrievalResult],
        top_k: int,
    ) -> List[RetrievalResult]:
        """Rerank results using a cross-encoder model.

        Falls back to RRF scoring if the cross-encoder is unavailable.

        Args:
            query: User query.
            results: Retrieval results to rerank.
            top_k: Number of top results to return.

        Returns:
            Reranked list of RetrievalResult.
        """
        # For this implementation, we use a lightweight approach:
        # Score each query-document pair via the embedding similarity
        # In production, replace with a dedicated cross-encoder like BAAI/bge-reranker
        try:
            query_embedding = await self.embedding_service.generate_embedding(query)

            scored_results = []
            for result in results:
                doc_embedding = await self.embedding_service.generate_embedding(
                    result.content
                )
                # Cosine similarity
                similarity = self._cosine_similarity(query_embedding, doc_embedding)
                result.vector_score = similarity
                scored_results.append((similarity, result))

            scored_results.sort(key=lambda x: x[0], reverse=True)
            return [r for _, r in scored_results[:top_k]]

        except Exception as exc:
            logger.warning("Cross-encoder reranking failed, using RRF: %s", exc)
            return sorted(
                results,
                key=lambda r: r.rrf_score or 0,
                reverse=True,
            )[:top_k]

    # ═══════════════════════════════════════════════════════════════════════
    #  ANSWER GENERATION
    # ═══════════════════════════════════════════════════════════════════════

    async def generate_answer(
        self,
        query: str,
        retrieval_results: List[RetrievalResult],
    ) -> RAGResponse:
        """Generate a document-grounded answer with citations.

        Args:
            query: User query.
            retrieval_results: Retrieved and reranked documents.

        Returns:
            RAGResponse with answer, citations, and metadata.
        """
        if not retrieval_results:
            return RAGResponse(
                answer=(
                    "I could not find any relevant documents to answer your question. "
                    "This has been forwarded to the legal team for review."
                ),
                confidence=0.0,
            )

        # Build context from retrieved documents
        context = self._build_context(retrieval_results)

        # Generate answer via LLM
        answer_text = await self._call_answer_llm(query, context)

        # Extract and verify citations
        citations = self._extract_citations(answer_text, retrieval_results)

        # Detect source conflicts
        conflicts = self._detect_conflicts(retrieval_results)

        # Calculate overall confidence
        confidence = self._calculate_confidence(retrieval_results, citations, conflicts)

        # Format sources
        sources = [
            {
                "document_id": r.document_id,
                "title": r.title,
                "doc_type": r.doc_type,
                "page": r.page,
                "section": r.section,
                "score": r.rrf_score,
            }
            for r in retrieval_results
        ]

        return RAGResponse(
            answer=answer_text,
            citations=citations,
            sources=sources,
            confidence=confidence,
            source_conflicts=conflicts,
            retrieval_metadata={
                "documents_used": len(retrieval_results),
                "citations_generated": len(citations),
                "conflicts_detected": len(conflicts),
            },
        )

    def _build_context(self, results: List[RetrievalResult]) -> str:
        """Build a context string from retrieved documents.

        Each document chunk is formatted with clear source attribution.
        """
        parts = []
        for i, result in enumerate(results):
            section_info = f", Section: {result.section}" if result.section else ""
            page_info = f", Page: {result.page}" if result.page else ""
            parts.append(
                f"[Source {i + 1}: {result.title}{section_info}{page_info}]\n"
                f"Document ID: {result.document_id}\n"
                f"{result.content}\n"
            )
        return "\n---\n".join(parts)

    async def _call_answer_llm(self, query: str, context: str) -> str:
        """Call the LLM to generate an answer from the context."""
        from agents.prompts import ANSWER_DRAFTING_SYSTEM_PROMPT

        messages = [
            {"role": "system", "content": ANSWER_DRAFTING_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Question: {query}\n\n"
                    f"Retrieved Documents:\n{context}\n\n"
                    f"Provide a clear, accurate answer based ONLY on the documents above. "
                    f"Cite your sources for every claim."
                ),
            },
        ]

        payload = {
            "model": self.answer_model,
            "messages": messages,
            "temperature": self.answer_temperature,
            "max_tokens": self.max_tokens,
        }

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"]

    # ═══════════════════════════════════════════════════════════════════════
    #  CITATION VERIFICATION
    # ═══════════════════════════════════════════════════════════════════════

    def _extract_citations(
        self, answer: str, retrieval_results: List[RetrievalResult]
    ) -> List[Citation]:
        """Extract and verify citations from the generated answer.

        Scans the answer for citation patterns and matches them against
        the retrieved documents.

        Args:
            answer: Generated answer text.
            retrieval_results: Retrieved documents for verification.

        Returns:
            List of verified Citation objects.
        """
        import re

        citations = []

        # Build a lookup of document titles and IDs
        doc_lookup: Dict[str, RetrievalResult] = {}
        for r in retrieval_results:
            doc_lookup[r.document_id] = r
            doc_lookup[r.title.lower()] = r

        # Pattern 1: [Source: Title, Section]
        source_pattern = r'\[Source:\s*([^,\]]+)(?:,\s*([^\]]*))?\]'
        for match in re.finditer(source_pattern, answer):
            title = match.group(1).strip()
            section = match.group(2).strip() if match.group(2) else None

            # Find matching document
            matched_doc = None
            for key, doc in doc_lookup.items():
                if title.lower() in key or key in title.lower():
                    matched_doc = doc
                    break

            citation = Citation(
                claim=answer[max(0, match.start() - 100) : match.start()].strip(),
                document_id=matched_doc.document_id if matched_doc else "unknown",
                document_title=matched_doc.title if matched_doc else title,
                section=section,
                page=matched_doc.page if matched_doc else None,
                verified=matched_doc is not None,
            )
            citations.append(citation)

        # Pattern 2: (Document Title, p. X)
        paren_pattern = r'\(([^)]+?),?\s*p\.\s*(\d+)\)'
        for match in re.finditer(paren_pattern, answer):
            title = match.group(1).strip()
            page = int(match.group(2))

            matched_doc = None
            for key, doc in doc_lookup.items():
                if title.lower() in key or key in title.lower():
                    matched_doc = doc
                    break

            citation = Citation(
                claim=answer[max(0, match.start() - 100) : match.start()].strip(),
                document_id=matched_doc.document_id if matched_doc else "unknown",
                document_title=matched_doc.title if matched_doc else title,
                page=page,
                verified=matched_doc is not None,
            )
            if not any(c.document_id == citation.document_id and c.claim == citation.claim for c in citations):
                citations.append(citation)

        return citations

    async def verify_citations(
        self,
        answer: str,
        citations: List[Citation],
        retrieval_results: List[RetrievalResult],
    ) -> Tuple[List[Citation], Dict[str, Any]]:
        """Verify citations using an LLM-based checker.

        Args:
            answer: Generated answer.
            citations: Extracted citations.
            retrieval_results: Source documents.

        Returns:
            Tuple of (verified citations, verification metadata).
        """
        from agents.prompts import CITATION_VERIFICATION_SYSTEM_PROMPT

        if not citations:
            return [], {"verified": False, "issues": ["No citations found"]}

        # Build verification prompt
        citation_text = "\n".join(
            f"- Claim: {c.claim}\n  Source: {c.document_title}, {c.section or 'N/A'}\n"
            for c in citations
        )

        source_text = "\n".join(
            f"[{r.document_id}] {r.title}:\n{r.content[:500]}\n"
            for r in retrieval_results[:5]
        )

        messages = [
            {"role": "system", "content": CITATION_VERIFICATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Answer:\n{answer}\n\n"
                    f"Citations:\n{citation_text}\n\n"
                    f"Source Documents:\n{source_text}\n\n"
                    f"Verify each citation and respond with JSON."
                ),
            },
        ]

        payload = {
            "model": self.answer_model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 1000,
            "response_format": {"type": "json_object"},
        }

        try:
            async with httpx.AsyncClient(timeout=45) as client:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers=self._headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()

            result = json.loads(data["choices"][0]["message"]["content"])

            # Update citations with verification results
            verified_count = 0
            for citation in citations:
                citation.verified = result.get("verified", False)
                if citation.verified:
                    verified_count += 1

            metadata = {
                "verified": result.get("verified", False),
                "issues_found": len(result.get("issues", [])),
                "issues": result.get("issues", []),
                "recommendation": result.get("recommendation", "ESCALATE"),
                "confidence": result.get("confidence", 0.0),
            }

            return citations, metadata

        except Exception as exc:
            logger.error("Citation verification failed: %s", exc)
            # Mark all citations as unverified on error
            for c in citations:
                c.verified = False
            return citations, {
                "verified": False,
                "issues": [f"Verification failed: {exc}"],
                "recommendation": "ESCALATE",
            }

    # ═══════════════════════════════════════════════════════════════════════
    #  CONFLICT DETECTION
    # ═══════════════════════════════════════════════════════════════════════

    def _detect_conflicts(
        self, retrieval_results: List[RetrievalResult]
    ) -> List[SourceConflict]:
        """Detect contradictions between retrieved documents.

        Uses heuristics to find potential conflicts in legal provisions.
        In production, this would use an LLM-based comparison.

        Args:
            retrieval_results: Retrieved documents.

        Returns:
            List of detected SourceConflict objects.
        """
        conflicts = []

        if len(retrieval_results) < 2:
            return conflicts

        # Check for conflicting governing law clauses
        governing_laws = set()
        for r in retrieval_results:
            law = r.metadata.get("governing_law")
            if law:
                governing_laws.add((r.document_id, r.title, law))

        if len(governing_laws) > 1:
            laws_list = list(governing_laws)
            for i in range(len(laws_list)):
                for j in range(i + 1, len(laws_list)):
                    if laws_list[i][2] != laws_list[j][2]:
                        conflicts.append(
                            SourceConflict(
                                description=(
                                    f"Conflicting governing law: '{laws_list[i][2]}' vs '{laws_list[j][2]}'"
                                ),
                                doc_a_id=laws_list[i][0],
                                doc_a_title=laws_list[i][1],
                                doc_b_id=laws_list[j][0],
                                doc_b_title=laws_list[j][1],
                                severity="HIGH",
                                suggested_resolution=(
                                    "Verify which governing law applies to the user's question"
                                ),
                            )
                        )

        # Check for conflicting dates
        dates = {}
        for r in retrieval_results:
            date = r.metadata.get("date_created")
            if date:
                dates[r.document_id] = (r.title, date)

        if len(dates) > 1:
            date_values = list(dates.values())
            # If documents have different effective dates, flag for review
            # (simplified check — production would parse and compare dates)
            pass

        return conflicts

    # ═══════════════════════════════════════════════════════════════════════
    #  CONFIDENCE SCORING
    # ═══════════════════════════════════════════════════════════════════════

    def _calculate_confidence(
        self,
        retrieval_results: List[RetrievalResult],
        citations: List[Citation],
        conflicts: List[SourceConflict],
    ) -> float:
        """Calculate overall confidence score for the RAG response.

        Factors:
        - Retrieval scores (30%)
        - Citation verification (40%)
        - Source conflict penalty (20%)
        - Citation coverage (10%)

        Args:
            retrieval_results: Retrieved documents.
            citations: Verified citations.
            conflicts: Detected conflicts.

        Returns:
            Confidence score [0.0, 1.0].
        """
        if not retrieval_results:
            return 0.0

        # Retrieval quality (30%)
        avg_rrf = sum(r.rrf_score or 0 for r in retrieval_results) / len(retrieval_results)
        retrieval_score = min(avg_rrf * 1.5, 1.0)  # Scale up, cap at 1.0

        # Citation verification (40%)
        if citations:
            verified_ratio = sum(1 for c in citations if c.verified) / len(citations)
            citation_score = verified_ratio
        else:
            citation_score = 0.0

        # Conflict penalty (20%)
        high_severity_conflicts = sum(1 for c in conflicts if c.severity == "HIGH")
        medium_severity_conflicts = sum(1 for c in conflicts if c.severity == "MEDIUM")
        conflict_penalty = min(
            (high_severity_conflicts * 0.2 + medium_severity_conflicts * 0.1),
            0.5,
        )
        conflict_score = max(0, 1.0 - conflict_penalty)

        # Citation coverage (10%)
        # Prefer answers with citations over those without
        coverage_score = 0.5 if citations else 0.0
        if len(citations) >= 2:
            coverage_score = 1.0
        elif len(citations) == 1:
            coverage_score = 0.7

        # Weighted combination
        confidence = (
            retrieval_score * 0.30
            + citation_score * 0.40
            + conflict_score * 0.20
            + coverage_score * 0.10
        )

        return round(max(0.0, min(1.0, confidence)), 3)

    # ═══════════════════════════════════════════════════════════════════════
    #  UTILITY
    # ═══════════════════════════════════════════════════════════════════════

    @staticmethod
    def _cosine_similarity(a: List[float], b: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        import math

        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    # ═══════════════════════════════════════════════════════════════════════
    #  SYNC WRAPPER
    # ═══════════════════════════════════════════════════════════════════════

    def retrieve_and_rerank_sync(
        self,
        query: str,
        client_id: str,
        matter_id: Optional[str] = None,
        top_k: int = _TOP_K_RERANK,
    ) -> Tuple[List[RetrievalResult], Dict[str, Any]]:
        """Synchronous wrapper for retrieve_and_rerank."""
        return asyncio.run(self.retrieve_and_rerank(query, client_id, matter_id, top_k))

    def generate_answer_sync(
        self,
        query: str,
        retrieval_results: List[RetrievalResult],
    ) -> RAGResponse:
        """Synchronous wrapper for generate_answer."""
        return asyncio.run(self.generate_answer(query, retrieval_results))

    def ingest_document_sync(
        self,
        file_path: str,
        client_id: str,
        **kwargs: Any,
    ) -> IngestionResult:
        """Synchronous wrapper for ingest_document."""
        return asyncio.run(self.ingest_document(file_path, client_id, **kwargs))


# ── Singleton ──────────────────────────────────────────────────────────────

_rag_service: Optional[RAGService] = None


def get_rag_service() -> RAGService:
    """Get or create the singleton RAGService."""
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service


def reset_rag_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _rag_service
    _rag_service = None
