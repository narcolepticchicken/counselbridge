"""
CounselBridge AI — LangGraph State Definition

Defines the shared state schema for the attorney-supervised legal AI pipeline.
All nodes read from and write to this TypedDict state.

Conservative escalation: when in doubt, route to attorney review.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TypedDict


class CounselBridgeState(TypedDict, total=False):
    """Shared state for the CounselBridge LangGraph agent pipeline.

    Every node in the graph reads from and writes to fields on this state.
    The pipeline follows a fail-closed design: uncertain outcomes are
    escalated to attorney review rather than answered unsupervised.
    """

    # ── Incoming request fields ──────────────────────────────────────────
    message: str
    """Raw user message text."""

    user_id: str
    """Authenticated user identifier."""

    client_id: str
    """Legal client / entity identifier."""

    matter_id: str
    """Legal matter / case identifier."""

    channel: str
    """Channel of communication (e.g., 'web', 'slack', 'teams', 'email')."""

    thread_id: str
    """Conversation thread identifier for multi-turn context."""

    org_id: str
    """Organization / firm identifier."""

    # ── Pipeline packet fields ───────────────────────────────────────────
    intake_packet: Optional[Dict[str, Any]]
    """Output of intake_node: parsed/normalized message with entities."""

    auth_decision: Optional[Dict[str, Any]]
    """Output of scope_permission_node: authorization check result."""

    retrieval_packet: Optional[Dict[str, Any]]
    """Output of retrieval_node: retrieved documents with scores."""

    routing_decision: Optional[str]
    """Classification output. One of:
    - DIRECT_ANSWER   : Safe to answer from approved documents
    - ATTORNEY_REVIEW : Requires attorney review before responding
    - CLARIFICATION   : Need more info from user
    - BLOCKED         : Prohibited / out of scope
    """

    draft_response: Optional[str]
    """AI-generated draft answer grounded in retrieved documents."""

    citations: Optional[List[Dict[str, Any]]]
    """Verified citations for every claim in draft_response."""

    confidence: Optional[float]
    """Overall pipeline confidence score [0.0, 1.0]."""

    missing_info: Optional[List[str]]
    """List of missing information items when routing is CLARIFICATION."""

    review_item_id: Optional[str]
    """Attorney review queue item ID when escalated."""

    # ── Audit & error fields ─────────────────────────────────────────────
    trace_log: List[Dict[str, Any]]
    """Ordered decision traces for compliance auditing.

    Each entry:
        {
            "node": str,          # node name
            "timestamp": str,     # ISO-8601
            "decision": str,      # decision made
            "reason": str,        # human-readable rationale
            "metadata": Dict,     # additional context
        }
    """

    error: Optional[str]
    """Fatal error message that halts the pipeline."""


def create_initial_state(
    message: str,
    user_id: str,
    client_id: str,
    matter_id: str,
    channel: str,
    thread_id: str,
    org_id: str,
) -> CounselBridgeState:
    """Factory: build a fresh state dict for a new request.

    Args:
        message: Raw user message.
        user_id: Authenticated user id.
        client_id: Legal client id.
        matter_id: Matter / case id.
        channel: Communication channel.
        thread_id: Thread id.
        org_id: Organization id.

    Returns:
        CounselBridgeState with all pipeline fields initialized to None/empty
        and trace_log seeded with a START entry.
    """
    import datetime as _dt

    return {
        "message": message,
        "user_id": user_id,
        "client_id": client_id,
        "matter_id": matter_id,
        "channel": channel,
        "thread_id": thread_id,
        "org_id": org_id,
        "intake_packet": None,
        "auth_decision": None,
        "retrieval_packet": None,
        "routing_decision": None,
        "draft_response": None,
        "citations": None,
        "confidence": None,
        "missing_info": None,
        "review_item_id": None,
        "trace_log": [
            {
                "node": "START",
                "timestamp": _dt.datetime.utcnow().isoformat() + "Z",
                "decision": "pipeline_initialized",
                "reason": "New request entered the CounselBridge pipeline",
                "metadata": {
                    "channel": channel,
                    "matter_id": matter_id,
                    "client_id": client_id,
                },
            }
        ],
        "error": None,
    }


def append_trace(
    state: CounselBridgeState,
    node: str,
    decision: str,
    reason: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Append a decision trace entry to the state's trace_log.

    Args:
        state: Current pipeline state (mutated in-place).
        node: Name of the node making the decision.
        decision: Short decision string.
        reason: Human-readable rationale.
        metadata: Optional extra context.
    """
    import datetime as _dt

    entry: Dict[str, Any] = {
        "node": node,
        "timestamp": _dt.datetime.utcnow().isoformat() + "Z",
        "decision": decision,
        "reason": reason,
        "metadata": metadata or {},
    }
    state["trace_log"].append(entry)
