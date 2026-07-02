"""
CounselBridge Client & Matter Management Endpoints

CRUD for clients and their associated legal matters.
Enforces tenant isolation so users only see their org's data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from counselbridge.core.exceptions import NotFoundError, AuthorizationError, ConflictError
from counselbridge.models.client import Client
from counselbridge.models.matter import Matter
from counselbridge.models.user import User, UserRole

from .deps import (
    get_db,
    get_current_user,
    require_permissions,
    PaginationDep,
)
from .schemas import (
    ClientCreate,
    ClientUpdate,
    ClientResponse,
    MatterCreate,
    MatterUpdate,
    MatterResponse,
    PaginatedResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clients", tags=["clients"])


# ---------------------------------------------------------------------------
# Tenant helpers
# ---------------------------------------------------------------------------

def _apply_org_filter(stmt, user: User):
    """Restrict a query to the user's organization unless superadmin."""
    if not user.is_superadmin:
        stmt = stmt.where(Client.org_id == user.org_id)
    return stmt


def _apply_matter_org_filter(stmt, user: User):
    """Restrict a matter query to the user's organization unless superadmin."""
    if not user.is_superadmin:
        stmt = stmt.where(Matter.org_id == user.org_id)
    return stmt


# ============================================================================
# CLIENTS
# ============================================================================

# ---------------------------------------------------------------------------
# GET /api/v1/clients
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=PaginatedResponse,
    summary="List clients",
)
async def list_clients(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    search: Optional[str] = Query(None, description="Search by name or email"),
    org_id: Optional[str] = Query(None, description="Filter by organization"),
) -> PaginatedResponse:
    """
    List all clients visible to the current user.
    Admins see their org's clients; superadmins see all.
    """
    stmt = select(Client).where(Client.deleted_at.is_(None))
    stmt = _apply_org_filter(stmt, current_user)

    if org_id and current_user.is_superadmin:
        stmt = stmt.where(Client.org_id == org_id)

    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            (Client.name.ilike(pattern))
            | (Client.contact_email.ilike(pattern))
        )

    # Count
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        stmt.order_by(Client.name)
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    clients = result.scalars().all()

    # Build responses with matter counts
    items = []
    for client in clients:
        matter_count_result = await db.execute(
            select(func.count())
            .select_from(Matter)
            .where(Matter.client_id == client.id, Matter.deleted_at.is_(None))
        )
        matter_count = matter_count_result.scalar() or 0
        resp = ClientResponse.model_validate(client)
        resp.matters_count = matter_count
        items.append(resp)

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=items,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/clients
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a client",
)
async def create_client(
    req: ClientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientResponse:
    """
    Create a new client record. The client is associated with the
    current user's organization.
    """
    # Duplicate check
    existing = await db.execute(
        select(Client)
        .where(Client.name == req.name, Client.org_id == current_user.org_id)
    )
    if existing.scalar_one_or_none():
        raise ConflictError(f"Client '{req.name}' already exists in this organization")

    client = Client(
        name=req.name,
        contact_email=req.contact_email,
        contact_phone=req.contact_phone,
        address=req.address,
        notes=req.notes,
        org_id=req.org_id or current_user.org_id,
    )
    db.add(client)
    await db.flush()
    await db.refresh(client)

    logger.info(
        "Client %s created by user %s in org %s",
        client.id,
        current_user.id,
        client.org_id,
    )
    return ClientResponse.model_validate(client)


# ---------------------------------------------------------------------------
# GET /api/v1/clients/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/{client_id}",
    response_model=ClientResponse,
    summary="Get a client with matter count",
)
async def get_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientResponse:
    """Retrieve a single client by ID, including matter count."""
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Client does not belong to your organization")

    matter_count_result = await db.execute(
        select(func.count())
        .select_from(Matter)
        .where(Matter.client_id == client.id, Matter.deleted_at.is_(None))
    )
    resp = ClientResponse.model_validate(client)
    resp.matters_count = matter_count_result.scalar() or 0
    return resp


# ---------------------------------------------------------------------------
# PUT /api/v1/clients/{id}
# ---------------------------------------------------------------------------

@router.put(
    "/{client_id}",
    response_model=ClientResponse,
    summary="Update a client",
)
async def update_client(
    client_id: str,
    req: ClientUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientResponse:
    """Update client fields."""
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Client does not belong to your organization")

    if req.name is not None:
        client.name = req.name
    if req.contact_email is not None:
        client.contact_email = req.contact_email
    if req.contact_phone is not None:
        client.contact_phone = req.contact_phone
    if req.address is not None:
        client.address = req.address
    if req.notes is not None:
        client.notes = req.notes

    client.updated_at = datetime.now(timezone.utc)
    db.add(client)

    logger.info("Client %s updated by user %s", client.id, current_user.id)
    return ClientResponse.model_validate(client)


# ---------------------------------------------------------------------------
# DELETE /api/v1/clients/{id} — soft delete
# ---------------------------------------------------------------------------

@router.delete(
    "/{client_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a client",
)
async def delete_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """
    Soft-delete a client and all its associated matters.
    Requires admin or superadmin role.
    """
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Client does not belong to your organization")

    client.deleted_at = datetime.now(timezone.utc)
    db.add(client)

    # Soft-delete all matters for this client
    matters_result = await db.execute(
        select(Matter).where(
            Matter.client_id == client_id,
            Matter.deleted_at.is_(None),
        )
    )
    for matter in matters_result.scalars():
        matter.deleted_at = datetime.now(timezone.utc)
        db.add(matter)

    logger.info("Client %s and its matters soft-deleted by %s", client_id, current_user.id)


# ============================================================================
# MATTERS (nested under clients + standalone)
# ============================================================================

# ---------------------------------------------------------------------------
# GET /api/v1/clients/{id}/matters
# ---------------------------------------------------------------------------

@router.get(
    "/{client_id}/matters",
    response_model=PaginatedResponse,
    summary="List matters for a client",
)
async def list_client_matters(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: dict = PaginationDep,
    status: Optional[str] = Query(None, description="Filter by matter status"),
) -> PaginatedResponse:
    """List all matters belonging to a specific client."""
    # Verify client exists and user has access
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")
    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Access denied for this client")

    stmt = select(Matter).where(
        Matter.client_id == client_id,
        Matter.deleted_at.is_(None),
    )
    if status:
        stmt = stmt.where(Matter.status == status)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        stmt.order_by(Matter.created_at.desc())
        .offset(pagination["skip"])
        .limit(pagination["limit"])
    )
    result = await db.execute(stmt)
    matters = result.scalars().all()

    return PaginatedResponse(
        total=total,
        skip=pagination["skip"],
        limit=pagination["limit"],
        items=[MatterResponse.model_validate(m) for m in matters],
    )


# ---------------------------------------------------------------------------
# POST /api/v1/clients/{id}/matters
# ---------------------------------------------------------------------------

@router.post(
    "/{client_id}/matters",
    response_model=MatterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a matter for a client",
)
async def create_matter(
    client_id: str,
    req: MatterCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatterResponse:
    """Create a new legal matter under a client."""
    client = await db.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise NotFoundError("Client not found")

    if not current_user.is_superadmin and str(client.org_id) != str(current_user.org_id):
        raise AuthorizationError("Access denied for this client")

    matter = Matter(
        title=req.title,
        description=req.description,
        status=req.status,
        priority=req.priority,
        case_number=req.case_number,
        jurisdiction=req.jurisdiction,
        client_id=client_id,
        assignee_id=req.assignee_id,
        org_id=client.org_id,
    )
    db.add(matter)
    await db.flush()
    await db.refresh(matter)

    logger.info(
        "Matter %s created for client %s by user %s",
        matter.id,
        client_id,
        current_user.id,
    )
    return MatterResponse.model_validate(matter)


# ---------------------------------------------------------------------------
# GET /api/v1/matters/{id}
# ---------------------------------------------------------------------------

@router.get(
    "/matters/{matter_id}",
    response_model=MatterResponse,
    summary="Get a matter by ID",
)
async def get_matter(
    matter_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatterResponse:
    """Retrieve a single matter by ID."""
    matter = await db.get(Matter, matter_id)
    if matter is None or matter.deleted_at is not None:
        raise NotFoundError("Matter not found")

    if not current_user.is_superadmin and str(matter.org_id) != str(current_user.org_id):
        raise AuthorizationError("Matter does not belong to your organization")

    return MatterResponse.model_validate(matter)


# ---------------------------------------------------------------------------
# PUT /api/v1/matters/{id}
# ---------------------------------------------------------------------------

@router.put(
    "/matters/{matter_id}",
    response_model=MatterResponse,
    summary="Update a matter",
)
async def update_matter(
    matter_id: str,
    req: MatterUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatterResponse:
    """Update matter fields."""
    matter = await db.get(Matter, matter_id)
    if matter is None or matter.deleted_at is not None:
        raise NotFoundError("Matter not found")

    if not current_user.is_superadmin and str(matter.org_id) != str(current_user.org_id):
        raise AuthorizationError("Matter does not belong to your organization")

    if req.title is not None:
        matter.title = req.title
    if req.description is not None:
        matter.description = req.description
    if req.status is not None:
        matter.status = req.status.value
    if req.priority is not None:
        matter.priority = req.priority.value
    if req.case_number is not None:
        matter.case_number = req.case_number
    if req.jurisdiction is not None:
        matter.jurisdiction = req.jurisdiction
    if req.assignee_id is not None:
        matter.assignee_id = req.assignee_id

    matter.updated_at = datetime.now(timezone.utc)
    db.add(matter)

    logger.info("Matter %s updated by user %s", matter.id, current_user.id)
    return MatterResponse.model_validate(matter)
