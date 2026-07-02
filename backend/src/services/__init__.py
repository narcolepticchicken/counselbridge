"""
CounselBridge AI — Services

Core services for the legal AI platform:
- Document processing (parsing, chunking, metadata extraction)
- Embedding generation (OpenAI text-embedding-3-large)
- Document retrieval (pgvector + PostgreSQL FTS hybrid search)
- RAG pipeline (end-to-end retrieval-augmented generation)
- Attorney review queue management
- Audit logging and compliance reporting
- Chat orchestration (LangGraph integration)
"""

from __future__ import annotations

from services.document_processor import (
    DocumentChunk,
    DocumentMetadata,
    DocumentProcessor,
    get_document_processor,
    reset_document_processor,
)

from services.embedding import (
    EmbeddingService,
    EmbeddingError,
    get_embedding_service,
    reset_embedding_service,
)

from services.retrieval import (
    RetrievalResult,
    RetrievalService,
    RetrievalError,
    get_retrieval_service,
    reset_retrieval_service,
)

from services.rag import (
    Citation,
    IngestionResult,
    RAGResponse,
    RAGService,
    SourceConflict,
    RAGError,
    get_rag_service,
    reset_rag_service,
)

from services.review_service import (
    ReviewError,
    ReviewItem,
    ReviewPriority,
    ReviewService,
    ReviewStatus,
    UrgencySource,
    create_review_item_from_state,
    get_review_service,
    reset_review_service,
)

from services.audit_service import (
    AuditError,
    AuditService,
    get_audit_service,
    reset_audit_service,
)

from services.chat_service import (
    ChatError,
    ChatService,
    get_chat_service,
    reset_chat_service,
)

__all__ = [
    # Document Processor
    "DocumentChunk",
    "DocumentMetadata",
    "DocumentProcessor",
    "get_document_processor",
    "reset_document_processor",
    # Embedding
    "EmbeddingService",
    "EmbeddingError",
    "get_embedding_service",
    "reset_embedding_service",
    # Retrieval
    "RetrievalResult",
    "RetrievalService",
    "RetrievalError",
    "get_retrieval_service",
    "reset_retrieval_service",
    # RAG
    "Citation",
    "IngestionResult",
    "RAGResponse",
    "RAGService",
    "SourceConflict",
    "RAGError",
    "get_rag_service",
    "reset_rag_service",
    # Review
    "ReviewError",
    "ReviewItem",
    "ReviewPriority",
    "ReviewService",
    "ReviewStatus",
    "UrgencySource",
    "create_review_item_from_state",
    "get_review_service",
    "reset_review_service",
    # Audit
    "AuditError",
    "AuditService",
    "get_audit_service",
    "reset_audit_service",
    # Chat
    "ChatError",
    "ChatService",
    "get_chat_service",
    "reset_chat_service",
]

__version__ = "0.1.0"
