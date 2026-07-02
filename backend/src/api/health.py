"""
CounselBridge Health Check Endpoint

Provides liveness and readiness probes for monitoring and orchestration.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from counselbridge.core.config import settings

from .deps import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])

# Track startup time for uptime calculation
_START_TIME = time.perf_counter()


# ---------------------------------------------------------------------------
# GET /api/v1/health
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Health check (liveness + readiness)",
)
async def health_check(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """
    Combined liveness and readiness health check.

    **Checks:**
    - Database connectivity (readiness)
    - Application uptime (liveness)

    Returns 200 OK if healthy, 503 if any critical dependency is down.
    """
    checks: Dict[str, Any] = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": getattr(settings, "APP_VERSION", "unknown"),
        "environment": getattr(settings, "ENVIRONMENT", "production"),
    }
    healthy = True

    # Database health check
    try:
        db_start = time.perf_counter()
        await db.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - db_start) * 1000, 2)
        checks["database"] = {
            "status": "up",
            "latency_ms": db_latency_ms,
        }
    except Exception as exc:
        healthy = False
        checks["database"] = {
            "status": "down",
            "error": str(exc),
        }
        logger.error("Database health check failed: %s", exc)

    # Vector store health check (optional)
    # TODO: check vector store connectivity
    checks["vector_store"] = {
        "status": "up",  # placeholder
    }

    # Uptime
    uptime_seconds = round(time.perf_counter() - _START_TIME, 2)
    checks["uptime_seconds"] = uptime_seconds

    if not healthy:
        checks["status"] = "unhealthy"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=checks,
        )

    return checks


# ---------------------------------------------------------------------------
# GET /api/v1/health/ready
# ---------------------------------------------------------------------------

@router.get(
    "/ready",
    status_code=status.HTTP_200_OK,
    summary="Readiness probe",
)
async def readiness_check(db: AsyncSession = Depends(get_db)) -> Dict[str, str]:
    """
    Kubernetes-style readiness probe.

    Returns 200 when the application is ready to accept traffic.
    Returns 503 when critical dependencies are not yet available.
    """
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception as exc:
        logger.error("Readiness check failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "not_ready", "reason": str(exc)},
        )


# ---------------------------------------------------------------------------
# GET /api/v1/health/live
# ---------------------------------------------------------------------------

@router.get(
    "/live",
    status_code=status.HTTP_200_OK,
    summary="Liveness probe",
)
async def liveness_check() -> Dict[str, str]:
    """
    Kubernetes-style liveness probe.

    Returns 200 if the application process is alive.
    Does not check external dependencies.
    """
    return {"status": "alive"}
