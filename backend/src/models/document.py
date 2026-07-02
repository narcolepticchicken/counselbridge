"""Document, DocumentVersion, and DocumentChunk models for CounselBridge.

Implements full document management with:
- Version control (immutable versions)
- Vector embeddings for semantic search (pgvector)
- Automatic chunking for RAG retrieval
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.config import get_settings
from src.models.base import BaseModel, SoftDeleteMixin, TenantMixin

if TYPE_CHECKING:
    from src.models.user import User


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class DocumentType(str, Enum):
    """Classification of uploaded documents."""

    PLEADING = "pleading"           # Court filings
    CONTRACT = "contract"           # Agreements
    CORRESPONDENCE = "correspondence"  # Letters, emails
    MEMO = "memo"                   # Internal memos
    BRIEF = "brief"                 # Legal briefs
    DEPOSITION = "deposition"       # Transcripts
    DISCOVERY = "discovery"         # Discovery materials
    EVIDENCE = "evidence"           # Evidentiary documents
    NOTE = "note"                   # Notes
    OTHER = "other"


class ProcessingStatus(str, Enum):
    """Status of document processing pipeline."""

    PENDING = "pending"             # Uploaded, awaiting processing
    EXTRACTING = "extracting"       # Text extraction in progress
    CHUNKING = "chunking"           # Splitting into chunks
    EMBEDDING = "embedding"         # Generating vector embeddings
    COMPLETED = "completed"         # Ready for use
    FAILED = "failed"               # Processing failed


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


class Document(BaseModel, TenantMixin, SoftDeleteMixin):
    """A legal document in the CounselBridge system.

    Documents are versioned - the actual file content is stored in
    DocumentVersion, allowing full version history. Each document is
    automatically chunked and embedded for semantic search.
    """

    __tablename__ = "documents"

    # Identity
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        doc="Original filename as uploaded",
    )
    document_type: Mapped[DocumentType] = mapped_column(
        default=DocumentType.OTHER,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Storage
    storage_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        unique=True,
        index=True,
        doc="S3/minio object key or file path",
    )
    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        doc="MIME type (e.g., 'application/pdf')",
    )
    file_size_bytes: Mapped[int] = mapped_column(
        nullable=False,
        doc="File size in bytes",
    )

    # Classification
    status: Mapped[ProcessingStatus] = mapped_column(
        default=ProcessingStatus.PENDING,
        nullable=False,
    )
    is_confidential: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    is_redacted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    language: Mapped[Optional[str]] = mapped_column(
        String(10),
        nullable=True,
        doc="ISO 639-1 language code",
    )

    # Relationships
    matter_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    uploaded_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Versioning
    current_version_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    version_count: Mapped[int] = mapped_column(
        default=1,
        nullable=False,
    )

    # Metadata
    tags: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="JSON array of tag strings",
    )
    ocr_required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Whether OCR text extraction is needed",
    )
    ocr_completed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    source: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Origin: 'upload', 'email', 'integration', 'generated'",
    )

    # Relationships (SQLAlchemy)
    versions: Mapped[List["DocumentVersion"]] = relationship(
        "DocumentVersion",
        back_populates="document",
        lazy="selectin",
        order_by="DocumentVersion.version_number.desc()",
    )
    chunks: Mapped[List["DocumentChunk"]] = relationship(
        "DocumentChunk",
        back_populates="document",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Document(title='{self.title}', type='{self.document_type}')>"


# ---------------------------------------------------------------------------
# DocumentVersion
# ---------------------------------------------------------------------------


class DocumentVersion(BaseModel):
    """An immutable version of a document.

    Each time a document is updated, a new version is created.
    Previous versions are preserved for audit and rollback.
    """

    __tablename__ = "document_versions"

    # Identity
    version_number: Mapped[int] = mapped_column(
        nullable=False,
        doc="Sequential version number (1, 2, 3, ...)",
    )
    change_summary: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Description of changes in this version",
    )

    # Storage (immutable per version)
    storage_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        doc="Storage location for this version's file",
    )
    file_size_bytes: Mapped[int] = mapped_column(
        nullable=False,
    )
    checksum_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        doc="SHA-256 hash of the file content for integrity",
    )

    # Extracted content
    extracted_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Full extracted text content of the document",
    )
    extraction_method: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Method used: 'pypdf', 'unstructured', 'ocr', 'docx'",
    )
    page_count: Mapped[Optional[int]] = mapped_column(
        nullable=True,
    )
    word_count: Mapped[Optional[int]] = mapped_column(
        nullable=True,
    )

    # Relationships
    document_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # SQLAlchemy relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="versions",
        foreign_keys=[document_id],
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentVersion(document_id={self.document_id}, "
            f"version={self.version_number})>"
        )


# ---------------------------------------------------------------------------
# DocumentChunk (Vector Storage)
# ---------------------------------------------------------------------------


class DocumentChunk(BaseModel):
    """A text chunk with vector embedding for semantic search.

    Documents are split into overlapping chunks during processing.
    Each chunk is embedded using OpenAI's embedding model and stored
    in a pgvector column for similarity search via cosine distance.
    """

    __tablename__ = "document_chunks"

    # Content
    chunk_index: Mapped[int] = mapped_column(
        nullable=False,
        doc="Sequential index of this chunk within the document",
    )
    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="The actual text content of this chunk",
    )

    # Vector embedding (pgvector)
    embedding: Mapped[List[float]] = mapped_column(
        Vector(get_settings().EMBEDDING_DIMENSIONS),
        nullable=True,
        doc=f"Vector embedding ({get_settings().EMBEDDING_DIMENSIONS}d)",
    )

    # Chunking metadata
    token_count: Mapped[Optional[int]] = mapped_column(
        nullable=True,
    )
    char_count: Mapped[int] = mapped_column(
        nullable=False,
    )
    start_char: Mapped[int] = mapped_column(
        nullable=False,
        doc="Starting character position in the original document",
    )
    end_char: Mapped[int] = mapped_column(
        nullable=False,
        doc="Ending character position in the original document",
    )

    # Relationships
    document_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # SQLAlchemy relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="chunks",
        foreign_keys=[document_id],
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentChunk(document_id={self.document_id}, "
            f"index={self.chunk_index})>"
        )
