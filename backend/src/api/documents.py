"""
CounselBridge Document Management Endpoints

Handles document upload (multipart/form-data), CRUD, metadata updates,
reprocessing (re-ingestion), and version history.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, Form
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.config import settings
from counselbridge.core.exceptions import NotFoundError, AuthorizationError, ValidationError
from counselbridge.models.document import Document, DocumentVersion as DocumentVersionModel
from counselbridge.models.matter import Matter
from counselbridge.models.client import Client
from counselbridge.models.user import User, UserRole

from .deps import get_db, get_current_user, PaginationDep
from .schemas import (
    DocumentCreate,
    DocumentUpdate,
    DocumentResponse,
    DocumentVersion,
    DocumentUpload,
    DocumentStatus,
    DocumentType,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])

# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

UPLOAD_DIR = Path(getattr(settings, "UPLOAD_DIR", "/tmp/counselbridge/uploads"))


def _compute_file_hash(data: bytes) -> str:
    """Compute SHA-256 hash of file content."""
    return hashlib.sha256(data).hexdigest()


def _store_file(data: bytes, original_name: str, doc_id: str) -> tuple[str, int]:
    """Save file bytes to storage, return (stored_path, size_bytes)."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(original_name).suffix
    stored_name = f"{doc_id}{ext}"
    stored_path = UPLOAD_DIR / stored_name
    stored_path.write_bytes(data)
    return str(stored_path), len(data)


# ---------------------------------------------------------------------------
# POST /api/v1/documents — multipart upload
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document",
)
async def upload_document(
    file: UploadFile = File(..., description="Document file to upload"),
    title: Optional[str] = Form(None),
    document_type: str = Form("other"),
    matter_id: Optional[str] = Form(None),
    client_id: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """
    Upload a document file with associated metadata.

    The file is stored on disk, hashed, and a Document record is created
    with status `uploaded`. An async ingestion pipeline should pick up
    the document and transition status through `processing` to `indexed`.
    """
    # Validate file
    if file.size and file.size > 100 * 1024 * 1024:  # 100 MB
        raise ValidationError("File exceeds maximum size of 100 MB")

    content = await file.read()
    if not content:
        raise ValidationError("Empty file uploaded")

    file_hash = _compute_file_hash(content)

    # Validate matter/client ownership if provided
    if matter_id:
        matter = await db.get(Matter, matter_id)
        if matter is None or matter.deleted_at is not None:
            raise NotFoundError(f"Matter '{matter_id}' not found")
        if not current_user.is_superadmin and str(matter.org_id) != str(current_user.org_id):
            raise AuthorizationError("Matter does not belong to your organization")

    if client_id:
        client = await db.get(Client, client_id)
        if client is None or client.deleted_at is not None:
            raise NotFoundError(f"Client '{client_id}' not found")

    # Deduplication: check hash
    dup_stmt = select(Document).where(
        Document.file_hash == file_hash,
        Document.org_id == current_user.org_id,
        Document.deleted_at.is_(None),
    )
    dup = (await db.execute(dup_stmt)).scalar_one_or_none()
    if dup:
        logger.warning("Duplicate upload detected: hash=%s matches doc=%s", file_hash, dup.id)

    doc_id = str(uuid.uuid4())
    stored_path, file_size = _store_file(content, file.filename or "unnamed", doc_id)

    doc = Document(
        id=doc_id,
        title=title or (file.filename or "Untitled"),
        document_type=document_type,
        description=description,
        file_name=file.filename,
        file_size=file_size,
        file_hash=file_hash,
        mime_type=file.content_type,
        status=DocumentStatus.UPLOADED.value,
        storage_path=stored_path,
        matter_id=matter_id,
        client_id=client_id,
        org_id=current_user.org_id,
        uploaded_by=current_user.id,
    )
    db.add(doc)
    await db.flush()

    # Create initial version record
    version = DocumentVersionModel(
        document_id=doc_id,
        version_number=1,
        file_hash=file_hash,
        file_size=file_size,
        storage_path=stored_path,
        created_by=current_user.id,
        change_summary="Initial upload",
    )
    db.add(version)
    await db.flush()

    logger.info(
        "Document %s uploaded by user %s (%d bytes, type=%s)",
        doc.id,
        current_user.id,
        file_size,
        document_type,
    )

    return DocumentResponse.model_validate(doc)


# ---------------------------------------------------------------------------
# GET /api/v1/documents
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=PaginatedResponse,
    summary="List documents",
)
async def list_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    matter_id: Optional[str] = Query(None, description="Filter by matter"),
    client_id: Optional[str] = Query(None, description="Filter by client"),
    document_type: Optional[str] = Query(None, description="Filter by document type"),
    status: Optional[str] = Query(None, description="Filter by processing status"),
    search: Optional[str] = Query(None, description="Search title"),
) -> PaginatedResponse:
    """
    List documents with optional filters. Tenant-isolated by default.
    """
    stmt = select(Document).where(Document.deleted_at.is_(None))

    if not current_user.is_superadmin:
        stmt = stmt.where(Document.org_id == current_user.org_id)

    if matter_id:
        stmt = stmt.where(Document.matter_id == matter_id)
    if client_id:
        stmt = stmt.where(Document.client_id == client_id)
    if document_type:
        stmt = stmt.where(Document.document_type == document_type)
    if status:
        stmt = stmt.where(Document.status == status)
    if search:
        stmt = stmt.where(Document.title.ilike(f"%{search}%"))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        stmt.order_by(Document.created_at.desc())
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    docs = result.scalars().all()

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[DocumentResponse.model_validate(d) for d in docs],
    )


# ---------------------------------------------------------------------------
# GET /api/v1/documents/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get a document",
)
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Retrieve a single document by ID."""
    doc = await db.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise NotFoundError("Document not found")

    if not current_user.is_superadmin and str(doc.org_id) != str(current_user.org_id):
        raise AuthorizationError("Document does not belong to your organization")

    return DocumentResponse.model_validate(doc)


# ---------------------------------------------------------------------------
# PUT /api/v1/documents/{id}
# ---------------------------------------------------------------------------

@router.put(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Update document metadata",
)
async def update_document(
    document_id: str,
    req: DocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Update document metadata (title, type, description, matter linkage)."""
    doc = await db.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise NotFoundError("Document not found")

    if not current_user.is_superadmin and str(doc.org_id) != str(current_user.org_id):
        raise AuthorizationError("Document does not belong to your organization")

    if req.title is not None:
        doc.title = req.title
    if req.document_type is not None:
        doc.document_type = req.document_type.value
    if req.description is not None:
        doc.description = req.description
    if req.matter_id is not None:
        doc.matter_id = req.matter_id
    if req.metadata is not None:
        doc.metadata = req.metadata

    doc.updated_at = datetime.now(timezone.utc)
    db.add(doc)

    logger.info("Document %s updated by user %s", doc.id, current_user.id)
    return DocumentResponse.model_validate(doc)


# ---------------------------------------------------------------------------
# DELETE /api/v1/documents/{id} — soft delete
# ---------------------------------------------------------------------------

@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a document",
)
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft-delete a document. Requires admin, superadmin, or uploader."""
    doc = await db.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise NotFoundError("Document not found")

    is_owner = str(doc.uploaded_by) == str(current_user.id)
    is_admin = current_user.is_admin or current_user.is_superadmin
    if not (is_owner or is_admin):
        raise AuthorizationError("Only the uploader or an admin can delete this document")

    if not current_user.is_superadmin and str(doc.org_id) != str(current_user.org_id):
        raise AuthorizationError("Document does not belong to your organization")

    doc.deleted_at = datetime.now(timezone.utc)
    db.add(doc)

    logger.info("Document %s soft-deleted by user %s", doc.id, current_user.id)


# ---------------------------------------------------------------------------
# POST /api/v1/documents/{id}/reprocess
# ---------------------------------------------------------------------------

@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-ingest a document",
)
async def reprocess_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """
    Trigger re-processing (re-ingestion) of a document.

    Transitions status to `reprocessing`; the async pipeline will
    re-extract text, chunk, and re-index the document.
    """
    doc = await db.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise NotFoundError("Document not found")

    if not current_user.is_superadmin and str(doc.org_id) != str(current_user.org_id):
        raise AuthorizationError("Document does not belong to your organization")

    doc.status = DocumentStatus.REPROCESSING.value
    doc.updated_at = datetime.now(timezone.utc)
    db.add(doc)

    # TODO: enqueue reprocessing job in Celery/Redis queue
    # from counselbridge.tasks.ingestion import reprocess_document_task
    # reprocess_document_task.delay(document_id)

    logger.info("Document %s queued for reprocessing by user %s", doc.id, current_user.id)
    return DocumentResponse.model_validate(doc)


# ---------------------------------------------------------------------------
# GET /api/v1/documents/{id}/versions
# ---------------------------------------------------------------------------

@router.get(
    "/{document_id}/versions",
    response_model=PaginatedResponse,
    summary="List document versions",
)
async def list_document_versions(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
) -> PaginatedResponse:
    """List all version history entries for a document."""
    doc = await db.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise NotFoundError("Document not found")

    if not current_user.is_superadmin and str(doc.org_id) != str(current_user.org_id):
        raise AuthorizationError("Document does not belong to your organization")

    stmt = (
        select(DocumentVersionModel)
        .where(DocumentVersionModel.document_id == document_id)
        .order_by(DocumentVersionModel.version_number.desc())
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    versions = result.scalars().all()

    count_stmt = select(func.count()).select_from(
        select(DocumentVersionModel).where(DocumentVersionModel.document_id == document_id).subquery()
    )
    total = (await db.execute(count_stmt)).scalar() or 0

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[DocumentVersion.model_validate(v) for v in versions],
    )
