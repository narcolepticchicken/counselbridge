"""
CounselBridge AI — Chat Service

Main service interface for processing user messages through the LangGraph pipeline.
Handles thread management, message routing, response formatting, and integration
with the attorney review workflow.

This is the primary entry point for the CounselBridge chat API.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import asyncpg

from agents.graph import get_compiled_graph
from agents.state import CounselBridgeState, append_trace, create_initial_state

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://counselbridge:password@localhost:5432/counselbridge",
)

_MAX_HISTORY_MESSAGES = int(os.environ.get("MAX_HISTORY_MESSAGES", "50"))


class ChatError(Exception):
    """Raised when chat processing fails."""

    pass


# ── Chat Service ───────────────────────────────────────────────────────────


class ChatService:
    """Main chat service for processing user messages.

    Orchestrates the LangGraph pipeline for each incoming message,
    manages conversation threads, and formats responses.
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
    ) -> None:
        """Initialize the chat service.

        Args:
            database_url: PostgreSQL connection string.
        """
        self.database_url = database_url or _DATABASE_URL
        self._graph = None

        logger.info("ChatService initialized")

    @property
    def graph(self):
        """Lazy-load the compiled LangGraph."""
        if self._graph is None:
            self._graph = get_compiled_graph()
        return self._graph

    # ── Message Processing ─────────────────────────────────────────────────

    async def process_message(
        self,
        message: str,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Process a user message through the LangGraph pipeline.

        This is the main entry point for the chat API. It:
        1. Creates or gets the conversation thread
        2. Builds the initial state
        3. Runs the LangGraph pipeline
        4. Formats and returns the response

        Args:
            message: User message text.
            context: Dictionary with:
                - user_id: str (required)
                - client_id: str (required)
                - matter_id: str (required)
                - channel: str (required)
                - thread_id: str (optional)
                - org_id: str (required)

        Returns:
            Response dictionary with:
                - response: str — the response text
                - status: str — 'direct_answer' / 'escalated' / 'clarification' / 'error'
                - review_item_id: str or None
                - citations: list of citation dicts
                - confidence: float
                - trace_log: list of decision traces
        """
        # Validate context
        required = ["user_id", "client_id", "matter_id", "channel", "org_id"]
        for field in required:
            if field not in context:
                raise ChatError(f"Missing required context field: {field}")

        user_id = context["user_id"]
        client_id = context["client_id"]
        matter_id = context["matter_id"]
        channel = context["channel"]
        org_id = context["org_id"]

        # Get or create thread
        thread_id = context.get("thread_id") or await self.create_or_get_thread(
            user_id=user_id,
            channel=channel,
            client_id=client_id,
            matter_id=matter_id,
            org_id=org_id,
        )

        logger.info(
            "Processing message: user=%s, thread=%s, client=%s, matter=%s",
            user_id,
            thread_id,
            client_id,
            matter_id,
        )

        # Build initial state
        state = create_initial_state(
            message=message,
            user_id=user_id,
            client_id=client_id,
            matter_id=matter_id,
            channel=channel,
            thread_id=thread_id,
            org_id=org_id,
        )

        try:
            # Run the LangGraph pipeline
            result = await self._run_graph(state)

            # Format response based on routing decision
            routing = result.get("routing_decision")

            if routing == "DIRECT_ANSWER":
                return await self._handle_direct_answer(result, thread_id)
            elif routing == "ATTORNEY_REVIEW":
                return await self._handle_escalation(result, thread_id)
            elif routing == "CLARIFICATION":
                return await self._handle_clarification(result, thread_id)
            elif routing == "BLOCKED":
                return await self._handle_blocked(result, thread_id)
            else:
                # Unknown routing — escalate
                logger.warning("Unknown routing decision: %s, escalating", routing)
                return await self._handle_escalation(result, thread_id)

        except Exception as exc:
            logger.error("Pipeline execution failed: %s", exc)
            return await self._handle_error(state, str(exc), thread_id)

    # ── Thread Management ──────────────────────────────────────────────────

    async def create_or_get_thread(
        self,
        user_id: str,
        channel: str,
        client_id: Optional[str] = None,
        matter_id: Optional[str] = None,
        org_id: Optional[str] = None,
    ) -> str:
        """Create a new conversation thread or get an existing one.

        Args:
            user_id: User identifier.
            channel: Communication channel.
            client_id: Client identifier.
            matter_id: Matter identifier.
            org_id: Organization identifier.

        Returns:
            Thread ID string.
        """
        import uuid

        thread_id = str(uuid.uuid4())

        conn = await asyncpg.connect(self.database_url)
        try:
            # Check for existing active thread
            row = await conn.fetchrow(
                """
                SELECT id FROM conversation_threads
                WHERE user_id = $1 AND channel = $2 AND client_id = $3
                  AND matter_id = $4 AND status = 'active'
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                user_id,
                channel,
                client_id,
                matter_id,
            )

            if row:
                thread_id = str(row["id"])
                # Update last activity
                await conn.execute(
                    """
                    UPDATE conversation_threads
                    SET updated_at = $1, message_count = message_count + 1
                    WHERE id = $2
                    """,
                    datetime.now(timezone.utc),
                    thread_id,
                )
            else:
                # Create new thread
                await conn.execute(
                    """
                    INSERT INTO conversation_threads (
                        id, user_id, channel, client_id, matter_id, org_id,
                        status, created_at, updated_at, message_count
                    ) VALUES ($1, $2, $3, $4, $5, $6, 'active', $7, $7, 1)
                    """,
                    thread_id,
                    user_id,
                    channel,
                    client_id,
                    matter_id,
                    org_id,
                    datetime.now(timezone.utc),
                )

            return thread_id

        finally:
            await conn.close()

    async def get_thread_history(
        self,
        thread_id: str,
        limit: int = _MAX_HISTORY_MESSAGES,
    ) -> List[Dict[str, Any]]:
        """Get message history for a thread.

        Args:
            thread_id: Thread identifier.
            limit: Max messages to return.

        Returns:
            List of message dicts with role, content, timestamp.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            rows = await conn.fetch(
                """
                SELECT role, content, citations, confidence, created_at
                FROM thread_messages
                WHERE thread_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                thread_id,
                limit,
            )

            return [
                {
                    "role": row["role"],
                    "content": row["content"],
                    "citations": row["citations"],
                    "confidence": row["confidence"],
                    "timestamp": row["created_at"].isoformat() if row["created_at"] else None,
                }
                for row in reversed(rows)
            ]

        finally:
            await conn.close()

    async def save_message(
        self,
        thread_id: str,
        role: str,
        content: str,
        citations: Optional[List[Dict[str, Any]]] = None,
        confidence: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Save a message to the thread history.

        Args:
            thread_id: Thread identifier.
            role: 'user' or 'assistant'.
            content: Message text.
            citations: Optional citation list.
            confidence: Optional confidence score.
            metadata: Optional extra metadata.
        """
        conn = await asyncpg.connect(self.database_url)
        try:
            await conn.execute(
                """
                INSERT INTO thread_messages (
                    thread_id, role, content, citations, confidence, metadata, created_at
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                thread_id,
                role,
                content,
                json.dumps(citations or []),
                confidence,
                json.dumps(metadata or {}),
                datetime.now(timezone.utc),
            )

        finally:
            await conn.close()

    # ── Response Handlers ──────────────────────────────────────────────────

    async def _run_graph(self, state: CounselBridgeState) -> CounselBridgeState:
        """Execute the LangGraph pipeline.

        Args:
            state: Initial pipeline state.

        Returns:
            Final state after pipeline execution.
        """
        # For async execution with LangGraph
        import asyncio

        # LangGraph's ainvoke expects the state dict
        result = await self.graph.ainvoke(state)
        return result

    async def _handle_direct_answer(
        self, state: CounselBridgeState, thread_id: str
    ) -> Dict[str, Any]:
        """Handle a direct answer routing decision.

        Args:
            state: Final pipeline state.
            thread_id: Conversation thread ID.

        Returns:
            Formatted response dict.
        """
        answer = state.get("draft_response", "")
        citations = state.get("citations", []) or []
        confidence = state.get("confidence", 0.0)

        # Save to thread history
        await self.save_message(
            thread_id=thread_id,
            role="assistant",
            content=answer,
            citations=citations,
            confidence=confidence,
            metadata={"routing": "DIRECT_ANSWER"},
        )

        return {
            "response": answer,
            "status": "direct_answer",
            "review_item_id": None,
            "citations": citations,
            "confidence": confidence,
            "trace_log": state.get("trace_log", []),
        }

    async def _handle_escalation(
        self, state: CounselBridgeState, thread_id: str
    ) -> Dict[str, Any]:
        """Handle an attorney review escalation.

        Args:
            state: Final pipeline state.
            thread_id: Conversation thread ID.

        Returns:
            Formatted response dict indicating escalation.
        """
        review_item_id = state.get("review_item_id")

        # Build a professional escalation message
        escalation_msg = (
            "Your question has been forwarded to the legal team for review. "
            "An attorney will review your request and respond shortly.\n\n"
            f"Review Reference: {review_item_id or 'pending'}\n"
            f"Typical response time: {_get_sla_display()}"
        )

        # Save to thread history
        await self.save_message(
            thread_id=thread_id,
            role="assistant",
            content=escalation_msg,
            metadata={"routing": "ATTORNEY_REVIEW", "review_item_id": review_item_id},
        )

        return {
            "response": escalation_msg,
            "status": "escalated",
            "review_item_id": review_item_id,
            "citations": [],
            "confidence": 0.0,
            "trace_log": state.get("trace_log", []),
        }

    async def _handle_clarification(
        self, state: CounselBridgeState, thread_id: str
    ) -> Dict[str, Any]:
        """Handle a clarification request.

        Args:
            state: Final pipeline state.
            thread_id: Conversation thread ID.

        Returns:
            Formatted response dict with clarification questions.
        """
        missing = state.get("missing_info", []) or []

        clarification_msg = (
            "I'd be happy to help, but I need a bit more information:\n\n"
        )
        for i, item in enumerate(missing, 1):
            clarification_msg += f"{i}. {item}\n"

        # Save to thread history
        await self.save_message(
            thread_id=thread_id,
            role="assistant",
            content=clarification_msg,
            metadata={"routing": "CLARIFICATION", "missing_info": missing},
        )

        return {
            "response": clarification_msg,
            "status": "clarification",
            "review_item_id": None,
            "citations": [],
            "confidence": 0.0,
            "missing_info": missing,
            "trace_log": state.get("trace_log", []),
        }

    async def _handle_blocked(
        self, state: CounselBridgeState, thread_id: str
    ) -> Dict[str, Any]:
        """Handle a blocked request.

        Args:
            state: Final pipeline state.
            thread_id: Conversation thread ID.

        Returns:
            Formatted response dict.
        """
        block_msg = (
            "I'm unable to process this request as it falls outside the scope "
            "of approved documents or may involve privileged information. "
            "If you believe this is an error, please contact your legal team directly."
        )

        await self.save_message(
            thread_id=thread_id,
            role="assistant",
            content=block_msg,
            metadata={"routing": "BLOCKED"},
        )

        return {
            "response": block_msg,
            "status": "blocked",
            "review_item_id": None,
            "citations": [],
            "confidence": 0.0,
            "trace_log": state.get("trace_log", []),
        }

    async def _handle_error(
        self,
        state: CounselBridgeState,
        error: str,
        thread_id: str,
    ) -> Dict[str, Any]:
        """Handle a pipeline error.

        Args:
            state: Pipeline state at time of error.
            error: Error message.
            thread_id: Conversation thread ID.

        Returns:
            Safe error response dict.
        """
        import hashlib

        error_ref = f"CB-ERR-{hashlib.sha256(error.encode()).hexdigest()[:8].upper()}"

        error_msg = (
            "I apologize, but I encountered an issue processing your request. "
            "Your question has been forwarded to the legal team and will be "
            "reviewed promptly.\n\n"
            f"Reference: {error_ref}\n"
            "Expected response time: 1-2 business hours."
        )

        await self.save_message(
            thread_id=thread_id,
            role="assistant",
            content=error_msg,
            metadata={"routing": "ERROR", "error_ref": error_ref, "error": error},
        )

        return {
            "response": error_msg,
            "status": "error",
            "review_item_id": None,
            "citations": [],
            "confidence": 0.0,
            "error_ref": error_ref,
            "trace_log": state.get("trace_log", []),
        }

    # ── Direct Answer Handler (for external use) ───────────────────────────

    async def handle_direct_answer(self, state: CounselBridgeState) -> Dict[str, Any]:
        """Handle a direct answer (external entry point).

        Args:
            state: Pipeline state with DIRECT_ANSWER routing.

        Returns:
            Response dict.
        """
        return await self._handle_direct_answer(state, state.get("thread_id", ""))

    async def handle_escalation(self, state: CounselBridgeState) -> Dict[str, Any]:
        """Handle an escalation (external entry point).

        Args:
            state: Pipeline state with ATTORNEY_REVIEW routing.

        Returns:
            Response dict.
        """
        return await self._handle_escalation(state, state.get("thread_id", ""))


# ── Utility ────────────────────────────────────────────────────────────────


def _get_sla_display() -> str:
    """Get a human-readable SLA string."""
    sla_hours = int(os.environ.get("REVIEW_SLA_HOURS", "4"))
    if sla_hours <= 1:
        return "within 1 hour"
    elif sla_hours <= 4:
        return f"within {sla_hours} hours"
    elif sla_hours <= 24:
        return f"within {sla_hours} hours (same business day)"
    else:
        return f"within {sla_hours // 24} business day(s)"


# ── Singleton ──────────────────────────────────────────────────────────────

_chat_service: Optional[ChatService] = None


def get_chat_service() -> ChatService:
    """Get or create the singleton ChatService."""
    global _chat_service
    if _chat_service is None:
        _chat_service = ChatService()
    return _chat_service


def reset_chat_service() -> None:
    """Reset the singleton (useful for testing)."""
    global _chat_service
    _chat_service = None
