"""
CounselBridge AI — Agent Components

LangGraph agent orchestration for attorney-supervised legal AI.

Exports:
- State types and utilities
- All pipeline nodes
- Graph builder and compiler
- Classification service
- System prompts
"""

from __future__ import annotations

from agents.state import (
    CounselBridgeState,
    append_trace,
    create_initial_state,
)

from agents.nodes import (
    NODE_REGISTRY,
    intake_node,
    scope_permission_node,
    retrieval_node,
    classification_node,
    answer_drafting_node,
    citation_verifier_node,
    escalation_router_node,
    error_handler_node,
    clarification_node,
)

from agents.graph import (
    build_graph,
    compile_graph,
    get_compiled_graph,
    reset_graph,
    resume_after_attorney_review,
)

from agents.classifier import (
    ClassifierService,
    ClassificationResult,
    IntentCategory,
    RoutingDecision,
    classify_query,
    classify_query_sync,
    score_complexity,
    score_document_sufficiency,
)

from agents.prompts import (
    INTAKE_SYSTEM_PROMPT,
    CLASSIFICATION_SYSTEM_PROMPT,
    CLASSIFICATION_EXAMPLES,
    ANSWER_DRAFTING_SYSTEM_PROMPT,
    CITATION_VERIFICATION_SYSTEM_PROMPT,
    ESCALATION_SYSTEM_PROMPT,
    SCOPE_PERMISSION_SYSTEM_PROMPT,
    CLARIFICATION_PROMPT,
    ERROR_RESPONSE_PROMPT,
    RETRIEVAL_QUERY_ENHANCEMENT_PROMPT,
    MANDATORY_DISCLAIMER,
)

__all__ = [
    # State
    "CounselBridgeState",
    "append_trace",
    "create_initial_state",
    # Nodes
    "NODE_REGISTRY",
    "intake_node",
    "scope_permission_node",
    "retrieval_node",
    "classification_node",
    "answer_drafting_node",
    "citation_verifier_node",
    "escalation_router_node",
    "error_handler_node",
    "clarification_node",
    # Graph
    "build_graph",
    "compile_graph",
    "get_compiled_graph",
    "reset_graph",
    "resume_after_attorney_review",
    # Classifier
    "ClassifierService",
    "ClassificationResult",
    "IntentCategory",
    "RoutingDecision",
    "classify_query",
    "classify_query_sync",
    "score_complexity",
    "score_document_sufficiency",
    # Prompts
    "INTAKE_SYSTEM_PROMPT",
    "CLASSIFICATION_SYSTEM_PROMPT",
    "CLASSIFICATION_EXAMPLES",
    "ANSWER_DRAFTING_SYSTEM_PROMPT",
    "CITATION_VERIFICATION_SYSTEM_PROMPT",
    "ESCALATION_SYSTEM_PROMPT",
    "SCOPE_PERMISSION_SYSTEM_PROMPT",
    "CLARIFICATION_PROMPT",
    "ERROR_RESPONSE_PROMPT",
    "RETRIEVAL_QUERY_ENHANCEMENT_PROMPT",
    "MANDATORY_DISCLAIMER",
]

__version__ = "0.1.0"
