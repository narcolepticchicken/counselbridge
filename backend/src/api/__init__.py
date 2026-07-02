"""
CounselBridge API - Router Aggregation

All API routers are assembled here for mounting in the main FastAPI application.
"""

from fastapi import APIRouter

from . import auth, users, clients, documents, chat, review, admin, search, health

api_router = APIRouter()

# Auth endpoints (no prefix, mounted at /auth)
api_router.include_router(auth.router, tags=["auth"])

# API v1 endpoints (all prefixed with /api/v1)
api_router.include_router(users.router, prefix="/api/v1", tags=["users"])
api_router.include_router(clients.router, prefix="/api/v1", tags=["clients"])
api_router.include_router(documents.router, prefix="/api/v1", tags=["documents"])
api_router.include_router(chat.router, prefix="/api/v1", tags=["chat"])
api_router.include_router(review.router, prefix="/api/v1", tags=["review"])
api_router.include_router(admin.router, prefix="/api/v1", tags=["admin"])
api_router.include_router(search.router, prefix="/api/v1", tags=["search"])
api_router.include_router(health.router, prefix="/api/v1", tags=["health"])

__all__ = ["api_router"]
