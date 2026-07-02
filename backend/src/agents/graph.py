"""
CounselBridge AI — LangGraph Graph Builder

Builds the state machine with all nodes, defines conditional edges,
and compiles the graph with checkpointing. Includes human-in-the-loop
interrupts at attorney review points.

Pipeline Flow:
    START → intake → scope_permission → retrieval → classification
    ├── DIRECT_ANSWER → answer_drafting → citation_verifier → END
    ├── ATTORNEY_REVIEW → escalation_router → [INTERRUPT] → END
    ├── CLARIFICATION → clarification_node → END
    └── BLOCKED → END

Error handling: any node failure routes to error_handler → END
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Dict, List, Literal, Optional

from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from agents.nodes import (
    NODE_REGISTRY,
    answer_drafting_node,
    citation_verifier_node,
    classification_node,
    clarification_node,
    escalation_router_node,
    error_handler_node,
    intake_node,
    retrieval_node,
    scope_permission_node,
)
from agents.state import CounselBridgeState, append_trace

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_CHECKPOINT_DIR = os.environ.get("CHECKPOINT_DIR", "")
_USE_MEMORY_CHECKPOINTER = os.environ.get("USE_MEMORY_CHECKPOINTER", "true").lower() == "true"


# ═══════════════════════════════════════════════════════════════════════════
#  CONDITIONAL EDGE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════


def route_after_intake(state: CounselBridgeState) -> str:
    """Route after intake_node.

    Intake always succeeds (has fallback), so proceed to scope permission.

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"
    return "scope_permission_node"


def route_after_scope_permission(state: CounselBridgeState) -> str:
    """Route after scope_permission_node.

    If authorization fails, block the request.
    Otherwise proceed to retrieval.

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"

    auth = state.get("auth_decision", {})
    if not auth or not auth.get("authorized", False):
        # Log the security event
        logger.warning(
            "Access denied: user=%s, client=%s, reason=%s",
            state.get("user_id"),
            state.get("client_id"),
            auth.get("reason", "unknown") if auth else "no_auth_decision",
        )
        # Block but still log through error handler for audit
        return "error_handler_node"

    return "retrieval_node"


def route_after_retrieval(state: CounselBridgeState) -> str:
    """Route after retrieval_node.

    Always proceed to classification regardless of retrieval results.

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"
    return "classification_node"


def route_after_classification(state: CounselBridgeState) -> str:
    """Route after classification_node.

    Routes based on the routing_decision field:
    - DIRECT_ANSWER → answer_drafting_node
    - ATTORNEY_REVIEW → escalation_router_node
    - CLARIFICATION → clarification_node
    - BLOCKED → END (via error_handler for audit)
    - ERROR → error_handler_node

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"

    routing = state.get("routing_decision")

    if routing == "DIRECT_ANSWER":
        return "answer_drafting_node"
    elif routing == "ATTORNEY_REVIEW":
        return "escalation_router_node"
    elif routing == "CLARIFICATION":
        return "clarification_node"
    elif routing == "BLOCKED":
        return "error_handler_node"
    else:
        # Unknown routing — fail closed to attorney review
        logger.warning(
            "Unknown routing decision '%s' for thread=%s, escalating",
            routing,
            state.get("thread_id"),
        )
        state["routing_decision"] = "ATTORNEY_REVIEW"
        return "escalation_router_node"


def route_after_answer_drafting(state: CounselBridgeState) -> str:
    """Route after answer_drafting_node.

    Proceed to citation verification if a draft was created.
    Otherwise escalate.

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"

    if not state.get("draft_response"):
        # No draft generated — escalate
        state["routing_decision"] = "ATTORNEY_REVIEW"
        return "escalation_router_node"

    return "citation_verifier_node"


def route_after_citation_verifier(state: CounselBridgeState) -> str:
    """Route after citation_verifier_node.

    If citations are verified and confidence is high, return the answer.
    Otherwise, escalate to attorney review.

    Args:
        state: Current pipeline state.

    Returns:
        Next node name.
    """
    if state.get("error"):
        return "error_handler_node"

    # Check if routing was changed to ATTORNEY_REVIEW by the verifier
    if state.get("routing_decision") == "ATTORNEY_REVIEW":
        return "escalation_router_node"

    confidence = state.get("confidence", 0.0) or 0.0

    # Final confidence check — if too low, escalate anyway
    if confidence < 0.7:
        logger.info(
            "Final confidence %.2f below threshold for thread=%s, escalating",
            confidence,
            state.get("thread_id"),
        )
        state["routing_decision"] = "ATTORNEY_REVIEW"
        append_trace(
            state=state,
            node="route_after_citation_verifier",
            decision="ATTORNEY_REVIEW",
            reason=f"Final confidence {confidence:.2f} below 0.7 threshold",
        )
        return "escalation_router_node"

    # All checks passed — return the answer
    return END


def route_after_escalation(state: CounselBridgeState) -> str:
    """Route after escalation_router_node.

    The pipeline ends after escalation — the attorney review process
    handles the response asynchronously.

    Args:
        state: Current pipeline state.

    Returns:
        END node.
    """
    if state.get("error"):
        return "error_handler_node"
    return END


def route_after_clarification(state: CounselBridgeState) -> str:
    """Route after clarification_node.

    The pipeline ends after sending a clarification request.
    It will resume when the user provides the missing information.

    Args:
        state: Current pipeline state.

    Returns:
        END node.
    """
    if state.get("error"):
        return "error_handler_node"
    return END


def route_after_error_handler(state: CounselBridgeState) -> str:
    """Route after error_handler_node.

    Always ends the pipeline after error handling.

    Args:
        state: Current pipeline state.

    Returns:
        END node.
    """
    return END


# ═══════════════════════════════════════════════════════════════════════════
#  GRAPH BUILDER
# ═══════════════════════════════════════════════════════════════════════════


def build_graph() -> StateGraph:
    """Build the LangGraph state machine.

    Constructs the graph with all nodes and conditional edges.

    Returns:
        StateGraph ready for compilation.
    """
    # Initialize the graph with our state type
    graph = StateGraph(CounselBridgeState)

    # ── Add Nodes ──────────────────────────────────────────────────────────

    graph.add_node("intake_node", intake_node)
    graph.add_node("scope_permission_node", scope_permission_node)
    graph.add_node("retrieval_node", retrieval_node)
    graph.add_node("classification_node", classification_node)
    graph.add_node("answer_drafting_node", answer_drafting_node)
    graph.add_node("citation_verifier_node", citation_verifier_node)
    graph.add_node("escalation_router_node", escalation_router_node)
    graph.add_node("clarification_node", clarification_node)
    graph.add_node("error_handler_node", error_handler_node)

    # ── Define Edges ───────────────────────────────────────────────────────

    # START → intake
    graph.add_edge(START, "intake_node")

    # intake → scope_permission (always)
    graph.add_conditional_edges(
        "intake_node",
        route_after_intake,
        {
            "scope_permission_node": "scope_permission_node",
            "error_handler_node": "error_handler_node",
        },
    )

    # scope_permission → retrieval OR error
    graph.add_conditional_edges(
        "scope_permission_node",
        route_after_scope_permission,
        {
            "retrieval_node": "retrieval_node",
            "error_handler_node": "error_handler_node",
        },
    )

    # retrieval → classification (always)
    graph.add_conditional_edges(
        "retrieval_node",
        route_after_retrieval,
        {
            "classification_node": "classification_node",
            "error_handler_node": "error_handler_node",
        },
    )

    # classification → answer_drafting / escalation / clarification / error
    graph.add_conditional_edges(
        "classification_node",
        route_after_classification,
        {
            "answer_drafting_node": "answer_drafting_node",
            "escalation_router_node": "escalation_router_node",
            "clarification_node": "clarification_node",
            "error_handler_node": "error_handler_node",
        },
    )

    # answer_drafting → citation_verifier OR escalation
    graph.add_conditional_edges(
        "answer_drafting_node",
        route_after_answer_drafting,
        {
            "citation_verifier_node": "citation_verifier_node",
            "escalation_router_node": "escalation_router_node",
        },
    )

    # citation_verifier → END OR escalation
    graph.add_conditional_edges(
        "citation_verifier_node",
        route_after_citation_verifier,
        {
            "escalation_router_node": "escalation_router_node",
            END: END,
        },
    )

    # escalation_router → END
    graph.add_conditional_edges(
        "escalation_router_node",
        route_after_escalation,
        {
            "error_handler_node": "error_handler_node",
            END: END,
        },
    )

    # clarification → END
    graph.add_conditional_edges(
        "clarification_node",
        route_after_clarification,
        {
            "error_handler_node": "error_handler_node",
            END: END,
        },
    )

    # error_handler → END (always)
    graph.add_conditional_edges(
        "error_handler_node",
        route_after_error_handler,
        {
            END: END,
        },
    )

    logger.info("Graph built with %d nodes", len(NODE_REGISTRY) + 1)
    return graph


def compile_graph(graph: Optional[StateGraph] = None, checkpointer: Optional[Any] = None) -> Any:
    """Compile the graph with checkpointing.

    Args:
        graph: Optional pre-built StateGraph. If None, builds a new one.
        checkpointer: Optional checkpointer instance. If None, uses MemorySaver.

    Returns:
        Compiled graph ready for invocation.
    """
    if graph is None:
        graph = build_graph()

    if checkpointer is None:
        if _USE_MEMORY_CHECKPOINTER:
            checkpointer = MemorySaver()
        else:
            # Use persistent SQLite checkpointer
            from langgraph.checkpoint.sqlite import SqliteSaver
            import sqlite3

            conn = sqlite3.connect(os.path.join(_CHECKPOINT_DIR or "/tmp", "counselbridge_checkpoints.db"))
            checkpointer = SqliteSaver(conn)

    compiled = graph.compile(
        checkpointer=checkpointer,
        interrupt_after=["escalation_router_node"],  # Human-in-the-loop at attorney review
    )

    logger.info("Graph compiled with checkpointer=%s", type(checkpointer).__name__)
    return compiled


# ═══════════════════════════════════════════════════════════════════════════
#  HUMAN-IN-THE-LOOP RESUME
# ═══════════════════════════════════════════════════════════════════════════


async def resume_after_attorney_review(
    thread_id: str,
    review_decision: Literal["approve", "reject", "request_info"],
    edited_response: Optional[str] = None,
    rejection_reason: Optional[str] = None,
    info_request: Optional[str] = None,
) -> Dict[str, Any]:
    """Resume the pipeline after attorney review.

    This function is called when an attorney has reviewed an escalated item
    and made a decision. It updates the state and continues the pipeline.

    Args:
        thread_id: The conversation thread ID.
        review_decision: The attorney's decision.
        edited_response: Edited response (if approved with edits).
        rejection_reason: Reason for rejection.
        info_request: Question for the user (if requesting info).

    Returns:
        Updated state dict.
    """
    from services.review_service import get_review_service

    review_service = get_review_service()

    if review_decision == "approve":
        # Update state with approved/edited response
        return {
            "routing_decision": "DIRECT_ANSWER",
            "draft_response": edited_response or "Approved by attorney.",
            "review_item_id": None,
        }
    elif review_decision == "reject":
        return {
            "routing_decision": "ATTORNEY_REVIEW",
            "draft_response": f"Rejected by attorney: {rejection_reason or 'No reason provided'}",
        }
    elif review_decision == "request_info":
        return {
            "routing_decision": "CLARIFICATION",
            "missing_info": [info_request or "Additional information requested by attorney"],
        }

    return {"routing_decision": "ATTORNEY_REVIEW"}


# ═══════════════════════════════════════════════════════════════════════════
#  SINGLETON
# ═══════════════════════════════════════════════════════════════════════════

_compiled_graph = None


def get_compiled_graph():
    """Get or create the singleton compiled graph.

    Returns:
        Compiled LangGraph.
    """
    global _compiled_graph
    if _compiled_graph is None:
        graph = build_graph()
        _compiled_graph = compile_graph(graph)
    return _compiled_graph


def reset_graph() -> None:
    """Reset the singleton (useful for testing)."""
    global _compiled_graph
    _compiled_graph = None
