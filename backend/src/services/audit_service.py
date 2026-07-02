"""
CounselBridge AI — Audit Service

Comprehensive audit logging for compliance, security, and decision tracing.
All significant events in the AI pipeline are logged with structured data
for later review and regulatory reporting.

Design principles:
- Immutable audit records — never update, only append
- Structured JSON for machine parsing
- Human-readable reason fields
- Automatic timestamping
- Tamper-evident hashing (optional)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import asyncpg

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://counselbridge:password@localhost:5432/counselbridge",
)

_AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "audit_log")
_ENABLE_HASHING = os.environ.get("AUDIT_ENABLE_HASHING", "true").lower() == "true"


class AuditError(Exception):
    """Raised when audit logging fails."""

    pass


# ── Audit Service ──────────────────────────────────────────────────────────


class AuditService:
    """Service for logging and querying audit records.

    All audit entries are immutable append-only records stored in PostgreSQL.
    Each record includes a SHA-256 hash for tamper detection.
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
        enable_hashing: bool = _ENABLE_HASHING,
    ) -> None:
        """Initialize the audit service.

        Args:
            database_url: PostgreSQL connection string.
            enable_hashing: Whether to compute tamper-evident hashes.
        """
        self.database_url = database_url or _DATABASE_URL
        self.enable_hashing = enable_hashing

        logger.info(
            "AuditService initialized: hashing=%s, table=%s",
            enable_hashing,
            _AUDIT_TABLE,
        )

    # ── Public Logging API ─────────────────────────────────────────────────

    async def log_classification_decision(self, data: Dict[str, Any]) -> str:
        """Log a classification decision event.

        Args:
            data: Must include:
                - thread_id: str
                - user_id: str
                - query: str
                - category: str
                - routing: str
                - confidence: float
                - reason: str
                - risk_flags: list (optional)
                - org_id: str (optional)

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="classification_decision",
            event_data=data,
        )

    async def log_retrieval_event(self, data: Dict[str, Any]) -> str:
        """Log a document retrieval event.

        Args:
            data: Must include:
                - thread_id: str
                - query: str
                - client_id: str
                - matter_id: str (optional)
                - documents_found: int
                - top_doc_scores: list of floats
                - filters_applied: dict (optional)
                - latency_ms: int (optional)

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="retrieval_event",
            event_data=data,
        )

    async def log_attorney_action(self, data: Dict[str, Any]) -> str:
        """Log an attorney review action.

        Args:
            data: Must include:
                - review_item_id: str
                - attorney_id: str
                - action: str (approve / reject / request_info / edit)
                - thread_id: str
                - original_routing: str
                - final_routing: str (optional)
                - reason: str (optional)

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="attorney_action",
            event_data=data,
        )

    async def log_security_event(self, data: Dict[str, Any]) -> str:
        """Log a security-related event.

        Args:
            data: Must include:
                - event_subtype: str (auth_failure / access_denied / ethical_wall / data_exfil)
                - user_id: str
                - resource: str (what was being accessed)
                - outcome: str (blocked / allowed / escalated)
                - reason: str
                - ip_address: str (optional)
                - org_id: str (optional)

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="security_event",
            event_data=data,
        )

    async def log_pipeline_event(self, data: Dict[str, Any]) -> str:
        """Log a general pipeline event (node entry/exit, error, etc.).

        Args:
            data: Must include:
                - thread_id: str
                - node: str
                - event: str (enter / exit / error / interrupt)
                - details: dict (optional)

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="pipeline_event",
            event_data=data,
        )

    async def log_citation_verification(self, data: Dict[str, Any]) -> str:
        """Log a citation verification result.

        Args:
            data: Must include:
                - thread_id: str
                - verified: bool
                - issues_found: int
                - recommendation: str
                - confidence: float

        Returns:
            The audit log entry ID.
        """
        return await self._insert_record(
            event_type="citation_verification",
            event_data=data,
        )

    # ── Query API ──────────────────────────────────────────────────────────

    async def get_audit_log(
        self,
        thread_id: Optional[str] = None,
        user_id: Optional[str] = None,
        event_type: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        org_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Query the audit log with filters.

        Args:
            thread_id: Filter by conversation thread.
            user_id: Filter by user.
            event_type: Filter by event type.
            start_date: Filter from date (ISO 8601).
            end_date: Filter to date (ISO 8601).
            org_id: Filter by organization.
            limit: Max records to return.
            offset: Pagination offset.

        Returns:
            List of audit log entries.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            where_parts = ["1=1"]
            params: List[Any] = []
            param_idx = 1

            if thread_id:
                where_parts.append(f"event_data->>'thread_id' = ${param_idx}")
                params.append(thread_id)
                param_idx += 1

            if user_id:
                where_parts.append(f"event_data->>'user_id' = ${param_idx}")
                params.append(user_id)
                param_idx += 1

            if event_type:
                where_parts.append(f"event_type = ${param_idx}")
                params.append(event_type)
                param_idx += 1

            if org_id:
                where_parts.append(f"event_data->>'org_id' = ${param_idx}")
                params.append(org_id)
                param_idx += 1

            if start_date:
                where_parts.append(f"created_at >= ${param_idx}")
                params.append(start_date)
                param_idx += 1

            if end_date:
                where_parts.append(f"created_at <= ${param_idx}")
                params.append(end_date)
                param_idx += 1

            where_clause = " AND ".join(where_parts)

            query = f"""
                SELECT
                    id,
                    event_type,
                    event_data,
                    entry_hash,
                    created_at
                FROM {_AUDIT_TABLE}
                WHERE {where_clause}
                ORDER BY created_at DESC
                LIMIT ${param_idx} OFFSET ${param_idx + 1}
            """
            params.extend([limit, offset])

            rows = await conn.fetch(query, *params)

            results = []
            for row in rows:
                entry = {
                    "id": str(row["id"]),
                    "event_type": row["event_type"],
                    "event_data": dict(row["event_data"]) if isinstance(row["event_data"], dict) else json.loads(row["event_data"]),
                    "entry_hash": row["entry_hash"],
                    "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                }
                results.append(entry)

            return results

        finally:
            await conn.close()

    async def generate_audit_report(
        self,
        start_date: str,
        end_date: str,
        org_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a summary audit report for a date range.

        Args:
            start_date: Report start date (ISO 8601).
            end_date: Report end date (ISO 8601).
            org_id: Optional organization filter.

        Returns:
            Report dictionary with summary statistics.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            org_filter = "AND event_data->>'org_id' = $3" if org_id else ""
            params = [start_date, end_date]
            if org_id:
                params.append(org_id)

            # Event type breakdown
            event_query = f"""
                SELECT event_type, COUNT(*) as count
                FROM {_AUDIT_TABLE}
                WHERE created_at >= $1 AND created_at <= $2
                {org_filter}
                GROUP BY event_type
                ORDER BY count DESC
            """
            event_rows = await conn.fetch(event_query, *params)

            # Classification routing breakdown
            routing_query = f"""
                SELECT event_data->>'routing' as routing, COUNT(*) as count
                FROM {_AUDIT_TABLE}
                WHERE event_type = 'classification_decision'
                  AND created_at >= $1 AND created_at <= $2
                {org_filter}
                GROUP BY event_data->>'routing'
                ORDER BY count DESC
            """
            routing_rows = await conn.fetch(routing_query, *params)

            # Security events
            security_query = f"""
                SELECT event_data->>'event_subtype' as subtype, COUNT(*) as count
                FROM {_AUDIT_TABLE}
                WHERE event_type = 'security_event'
                  AND created_at >= $1 AND created_at <= $2
                {org_filter}
                GROUP BY event_data->>'event_subtype'
                ORDER BY count DESC
            """
            security_rows = await conn.fetch(security_query, *params)

            # Total events
            total_query = f"""
                SELECT COUNT(*) as total
                FROM {_AUDIT_TABLE}
                WHERE created_at >= $1 AND created_at <= $2
                {org_filter}
            """
            total_row = await conn.fetchrow(total_query, *params)

            return {
                "report_period": {"start": start_date, "end": end_date},
                "org_id": org_id,
                "total_events": total_row["total"] if total_row else 0,
                "event_breakdown": [
                    {"event_type": r["event_type"], "count": r["count"]} for r in event_rows
                ],
                "routing_breakdown": [
                    {"routing": r["routing"] or "unknown", "count": r["count"]} for r in routing_rows
                ],
                "security_breakdown": [
                    {"subtype": r["subtype"] or "unknown", "count": r["count"]} for r in security_rows
                ],
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

        finally:
            await conn.close()

    async def verify_integrity(self, limit: int = 10000) -> Dict[str, Any]:
        """Verify the integrity of recent audit records by re-checking hashes.

        Args:
            limit: Maximum records to verify.

        Returns:
            Integrity report with pass/fail status.
        """
        if not self.enable_hashing:
            return {"status": "hashing_disabled", "checked": 0, "failed": 0}

        conn = await asyncpg.connect(self.database_url)
        try:
            rows = await conn.fetch(
                f"""
                SELECT id, event_type, event_data, entry_hash, created_at
                FROM {_AUDIT_TABLE}
                ORDER BY created_at DESC
                LIMIT $1
                """,
                limit,
            )

            failed = []
            for row in rows:
                recalculated = self._compute_hash(
                    row["event_type"],
                    row["event_data"],
                    row["created_at"].isoformat(),
                )
                if recalculated != row["entry_hash"]:
                    failed.append(str(row["id"]))

            return {
                "status": "integrity_verified" if not failed else "integrity_failed",
                "checked": len(rows),
                "failed": len(failed),
                "failed_ids": failed,
            }

        finally:
            await conn.close()

    # ── Internal Methods ───────────────────────────────────────────────────

    async def _insert_record(self, event_type: str, event_data: Dict[str, Any]) -> str:
        """Insert a single audit record.

        Args:
            event_type: Type of event.
            event_data: Event payload.

        Returns:
            The inserted record ID.
        """
        timestamp = datetime.now(timezone.utc)
        event_data["_logged_at"] = timestamp.isoformat()

        entry_hash = None
        if self.enable_hashing:
            entry_hash = self._compute_hash(event_type, event_data, timestamp.isoformat())

        conn = await asyncpg.connect(self.database_url)
        try:
            row = await conn.fetchrow(
                f"""
                INSERT INTO {_AUDIT_TABLE} (event_type, event_data, entry_hash, created_at)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                event_type,
                json.dumps(event_data),
                entry_hash,
                timestamp,
            )
            record_id = str(row["id"])
            logger.debug(
                "Audit record inserted: id=%s, type=%s", record_id, event_type
            )
            return record_id

        except Exception as exc:
            logger.error("Failed to insert audit record: %s", exc)
            raise AuditError(f"Audit logging failed: {exc}") from exc

        finally:
            await conn.close()

    def _compute_hash(self, event_type: str, event_data: Dict[str, Any], timestamp: str) -> str:
        """Compute a SHA-256 hash of the audit record for tamper detection."""
        payload = json.dumps(
            {"event_type": event_type, "event_data": event_data, "timestamp": timestamp},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ── Singleton ──────────────────────────────────────────────────────────────

_audit_service: Optional[AuditService] = None


def get_audit_service() -> AuditService:
    """Get or create the singleton AuditService."""
    global _audit_service
    if _audit_service is None:
        _audit_service = AuditService()
    return _audit_service


def reset_audit_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _audit_service
    _audit_service = None
