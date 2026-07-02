"""
CounselBridge AI — LangGraph Nodes

Defines all node functions for the attorney-supervised legal AI pipeline.
Each node is a pure function that takes a CounselBridgeState and returns
updates to the state (as a dict of changed fields).

Nodes:
- intake_node: Parse and normalize incoming message
- scope_permission_node: Verify user authorization
- retrieval_node: Retrieve documents from pgvector
- classification_node: Classify intent and route
- answer_drafting_node: Generate document-grounded answer
- citation_verifier_node: Verify all claims have sources
- escalation_router_node: Create attorney review item
- error_handler_node: Handle failures gracefully

Design: fail-closed — any error escalates to attorney review.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import httpx

from agents.prompts import (
    ANSWER_DRAFTING_SYSTEM_PROMPT,
    CITATION_VERIFICATION_SYSTEM_PROMPT,
    CLASSIFICATION_SYSTEM_PROMPT,
    CLASSIFICATION_EXAMPLES,
    ESCALATION_SYSTEM_PROMPT,
    INTAKE_SYSTEM_PROMPT,
    SCOPE_PERMISSION_SYSTEM_PROMPT,
    CLARIFICATION_PROMPT,
    ERROR_RESPONSE_PROMPT,
)
from agents.state import CounselBridgeState, append_trace

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
_DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "gpt-4o")
_FAST_MODEL = os.environ.get("FAST_AGENT_MODEL", "gpt-4o-mini")
_REQUEST_TIMEOUT = float(os.environ.get("AGENT_TIMEOUT", "45"))

_HEADERS = {
    "Authorization": f"Bearer {_OPENAI_API_KEY}",
    "Content-Type": "application/json",
}

# ── LLM Helper ─────────────────────────────────────────────────────────────


async def _call_llm(
    system_prompt: str,
    user_content: str,
    model: Optional[str] = None,
    temperature: float = 0.1,
    max_tokens: int = 1500,
    expect_json: bool = False,
) -> str:
    """Call the OpenAI Chat Completions API.

    Args:
        system_prompt: System prompt text.
        user_content: User message content.
        model: Model override.
        temperature: Sampling temperature.
        max_tokens: Max response tokens.
        expect_json: Whether to request JSON output.

    Returns:
        LLM response text.

    Raises:
        RuntimeError: If the API call fails.
    """
    payload: Dict[str, Any] = {
        "model": model or _DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    if expect_json:
        payload["response_format"] = {"type": "json_object"}

    try:
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=_HEADERS,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        raise RuntimeError(f"LLM API error: {exc}") from exc


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 1: INTAKE
# ═══════════════════════════════════════════════════════════════════════════


async def intake_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Parse and normalize the incoming user message.

    Extracts entities, normalizes the query, detects language,
    and flags sensitive content.

    Args:
        state: Current pipeline state.

    Returns:
        Dict with 'intake_packet' and updated 'trace_log'.
    """
    logger.info("intake_node: processing message for thread=%s", state.get("thread_id"))

    try:
        result = await _call_llm(
            system_prompt=INTAKE_SYSTEM_PROMPT,
            user_content=f"Message: {state['message']}\n\nContext: channel={state.get('channel')}, matter={state.get('matter_id')}",
            model=_FAST_MODEL,
            temperature=0.1,
            max_tokens=800,
            expect_json=True,
        )

        intake_packet = json.loads(result)

        append_trace(
            state=state,
            node="intake_node",
            decision="message_parsed",
            reason=f"Extracted {len(intake_packet.get('entities', []))} entities, "
                   f"language={intake_packet.get('detected_language', 'unknown')}",
            metadata={
                "entity_count": len(intake_packet.get("entities", [])),
                "language": intake_packet.get("detected_language"),
                "sensitivity_flags": intake_packet.get("sensitivity_flags", []),
            },
        )

        return {"intake_packet": intake_packet}

    except Exception as exc:
        logger.error("intake_node failed: %s", exc)
        # Create a minimal intake packet on failure
        fallback_packet = {
            "normalized_query": state["message"],
            "entities": [],
            "detected_language": "en",
            "sensitivity_flags": ["intake_parsing_failed"],
            "intent_preview": "unknown",
            "is_follow_up": False,
        }

        append_trace(
            state=state,
            node="intake_node",
            decision="intake_failed_fallback",
            reason=f"Intake parsing failed: {exc}. Using fallback.",
            metadata={"error": str(exc)},
        )

        return {"intake_packet": fallback_packet}


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 2: SCOPE PERMISSION
# ═══════════════════════════════════════════════════════════════════════════


async def scope_permission_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Verify user authorization for the requested client and matter.

    In production, this queries the authorization service.
    For this implementation, it uses an LLM-based check with rule validation.

    Args:
        state: Current pipeline state.

    Returns:
        Dict with 'auth_decision' and updated 'trace_log'.
    """
    logger.info(
        "scope_permission_node: user=%s, client=%s, matter=%s",
        state.get("user_id"),
        state.get("client_id"),
        state.get("matter_id"),
    )

    try:
        # Build the permission check prompt
        user_content = (
            f"User ID: {state['user_id']}\n"
            f"Client ID: {state['client_id']}\n"
            f"Matter ID: {state['matter_id']}\n"
            f"Org ID: {state['org_id']}\n"
            f"Channel: {state['channel']}\n"
            f"Query: {state.get('intake_packet', {}).get('normalized_query', state['message'])}"
        )

        result = await _call_llm(
            system_prompt=SCOPE_PERMISSION_SYSTEM_PROMPT,
            user_content=user_content,
            model=_FAST_MODEL,
            temperature=0.0,
            max_tokens=500,
            expect_json=True,
        )

        auth_decision = json.loads(result)

        # Rule-based guardrail: if ethical wall, always deny
        if auth_decision.get("ethical_wall", False):
            auth_decision["authorized"] = False
            auth_decision["reason"] = "Ethical wall in place — access denied"
            auth_decision["access_level"] = "NONE"

        append_trace(
            state=state,
            node="scope_permission_node",
            decision=("authorized" if auth_decision.get("authorized") else "denied"),
            reason=auth_decision.get("reason", "No reason provided"),
            metadata={
                "access_level": auth_decision.get("access_level"),
                "ethical_wall": auth_decision.get("ethical_wall"),
                "restrictions": auth_decision.get("restrictions", []),
            },
        )

        return {"auth_decision": auth_decision}

    except Exception as exc:
        logger.error("scope_permission_node failed: %s", exc)
        # Fail closed: deny access on error
        fallback = {
            "authorized": False,
            "reason": f"Authorization check failed: {exc}. Access denied by default.",
            "user_role": "unknown",
            "access_level": "NONE",
            "ethical_wall": False,
            "restrictions": ["auth_check_failed"],
        }

        append_trace(
            state=state,
            node="scope_permission_node",
            decision="auth_check_failed",
            reason=f"Authorization check error: {exc}. Failing closed.",
            metadata={"error": str(exc)},
        )

        return {"auth_decision": fallback}


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 3: RETRIEVAL
# ═══════════════════════════════════════════════════════════════════════════


async def retrieval_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Retrieve relevant documents from the vector store.

    Uses hybrid search (pgvector + FTS) to find the most relevant
    document chunks for the user's query.

    Args:
        state: Current pipeline state.

    Returns:
        Dict with 'retrieval_packet' and updated 'trace_log'.
    """
    logger.info("retrieval_node: retrieving documents for thread=%s", state.get("thread_id"))

    try:
        from services.retrieval import get_retrieval_service

        retrieval_service = get_retrieval_service()

        query = state.get("intake_packet", {}).get("normalized_query", state["message"])
        client_id = state["client_id"]
        matter_id = state.get("matter_id")

        results = await retrieval_service.get_relevant_documents(
            query=query,
            client_id=client_id,
            matter_id=matter_id,
            top_k=10,
        )

        retrieval_packet = {
            "query": query,
            "documents": [
                {
                    "document_id": r.document_id,
                    "chunk_id": r.chunk_id,
                    "title": r.title,
                    "content": r.content,
                    "doc_type": r.doc_type,
                    "page": r.page,
                    "section": r.section,
                    "score": r.rrf_score or r.vector_score or 0,
                    "metadata": r.metadata,
                }
                for r in results
            ],
            "total_results": len(results),
            "average_score": (
                sum(r.rrf_score or 0 for r in results) / len(results) if results else 0
            ),
        }

        append_trace(
            state=state,
            node="retrieval_node",
            decision=f"retrieved_{len(results)}_documents",
            reason=f"Retrieved {len(results)} documents, avg_score={retrieval_packet['average_score']:.3f}",
            metadata={
                "query": query,
                "total_results": len(results),
                "average_score": retrieval_packet["average_score"],
            },
        )

        return {"retrieval_packet": retrieval_packet}

    except Exception as exc:
        logger.error("retrieval_node failed: %s", exc)

        append_trace(
            state=state,
            node="retrieval_node",
            decision="retrieval_failed",
            reason=f"Document retrieval error: {exc}",
            metadata={"error": str(exc)},
        )

        return {
            "retrieval_packet": {
                "query": state.get("message", ""),
                "documents": [],
                "total_results": 0,
                "average_score": 0,
                "error": str(exc),
            }
        }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 4: CLASSIFICATION
# ═══════════════════════════════════════════════════════════════════════════


async def classification_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Classify intent and determine routing.

    Uses the ClassifierService with conservative escalation rules.

    Args:
        state: Current pipeline state.

    Returns:
        Dict with 'routing_decision', 'confidence', 'missing_info',
        and updated 'trace_log'.
    """
    logger.info("classification_node: classifying for thread=%s", state.get("thread_id"))

    try:
        from agents.classifier import ClassifierService, RoutingDecision

        classifier = ClassifierService()

        query = state.get("intake_packet", {}).get("normalized_query", state["message"])
        retrieval_context = state.get("retrieval_packet")

        result = await classifier.classify(
            query=query,
            retrieval_context=retrieval_context,
            user_role=state.get("auth_decision", {}).get("user_role"),
        )

        routing = result.routing.value
        missing = result.missing_info or []

        append_trace(
            state=state,
            node="classification_node",
            decision=routing,
            reason=result.reason,
            metadata={
                "category": result.category.value,
                "confidence": result.confidence,
                "complexity_score": result.complexity_score,
                "document_sufficiency": result.document_sufficiency,
                "risk_flags": result.risk_flags,
            },
        )

        return {
            "routing_decision": routing,
            "confidence": result.confidence,
            "missing_info": missing,
        }

    except Exception as exc:
        logger.error("classification_node failed: %s", exc)

        # Fail closed: escalate on classification error
        append_trace(
            state=state,
            node="classification_node",
            decision="ATTORNEY_REVIEW",
            reason=f"Classification failed: {exc}. Failing closed to attorney review.",
            metadata={"error": str(exc)},
        )

        return {
            "routing_decision": "ATTORNEY_REVIEW",
            "confidence": 0.0,
            "missing_info": ["Classification system error — attorney review required"],
        }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 5: ANSWER DRAFTING
# ═══════════════════════════════════════════════════════════════════════════


async def answer_drafting_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Generate a document-grounded answer with citations.

    Only called when routing_decision is DIRECT_ANSWER.

    Args:
        state: Current pipeline state with retrieval results.

    Returns:
        Dict with 'draft_response', 'citations', and updated 'trace_log'.
    """
    logger.info("answer_drafting_node: drafting answer for thread=%s", state.get("thread_id"))

    try:
        retrieval_packet = state.get("retrieval_packet", {})
        documents = retrieval_packet.get("documents", [])

        if not documents:
            append_trace(
                state=state,
                node="answer_drafting_node",
                decision="no_documents",
                reason="No documents retrieved — cannot draft answer",
            )
            return {
                "draft_response": (
                    "I could not find any relevant documents to answer your question. "
                    "This has been forwarded to the legal team for review."
                ),
                "citations": [],
            }

        # Build document context
        context_parts = []
        for i, doc in enumerate(documents[:8]):  # Limit context
            section_info = f", Section: {doc.get('section')}" if doc.get("section") else ""
            page_info = f", Page: {doc.get('page')}" if doc.get("page") else ""
            context_parts.append(
                f"[Document {i + 1}: {doc['title']}{section_info}{page_info}]\n"
                f"{doc['content']}\n"
            )
        context = "\n---\n".join(context_parts)

        query = state.get("intake_packet", {}).get("normalized_query", state["message"])

        user_content = (
            f"Question: {query}\n\n"
            f"Retrieved Documents:\n{context}\n\n"
            f"Provide a clear, accurate answer based ONLY on the documents above. "
            f"Cite your sources for every claim using the format [Source: Document Title, Section]."
        )

        answer = await _call_llm(
            system_prompt=ANSWER_DRAFTING_SYSTEM_PROMPT,
            user_content=user_content,
            model=_DEFAULT_MODEL,
            temperature=0.1,
            max_tokens=1500,
        )

        # Extract citations from the answer
        citations = _extract_citations_from_answer(answer, documents)

        append_trace(
            state=state,
            node="answer_drafting_node",
            decision="answer_drafted",
            reason=f"Drafted answer with {len(citations)} citations from {len(documents)} documents",
            metadata={
                "citation_count": len(citations),
                "document_count": len(documents),
                "answer_length": len(answer),
            },
        )

        return {
            "draft_response": answer,
            "citations": citations,
        }

    except Exception as exc:
        logger.error("answer_drafting_node failed: %s", exc)

        append_trace(
            state=state,
            node="answer_drafting_node",
            decision="drafting_failed",
            reason=f"Answer drafting error: {exc}",
            metadata={"error": str(exc)},
        )

        return {
            "draft_response": (
                "I apologize, but I was unable to generate an answer. "
                "Your question has been forwarded to the legal team for review."
            ),
            "citations": [],
        }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 6: CITATION VERIFIER
# ═══════════════════════════════════════════════════════════════════════════


async def citation_verifier_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Verify that all claims in the draft have proper citations.

    Checks that every factual claim is supported by a retrieved document.

    Args:
        state: Current pipeline state with draft_response and citations.

    Returns:
        Dict with updated 'confidence', potentially modified 'draft_response',
        and updated 'trace_log'.
    """
    logger.info(
        "citation_verifier_node: verifying citations for thread=%s",
        state.get("thread_id"),
    )

    try:
        draft = state.get("draft_response", "")
        citations = state.get("citations", []) or []
        documents = state.get("retrieval_packet", {}).get("documents", [])

        if not citations:
            append_trace(
                state=state,
                node="citation_verifier_node",
                decision="no_citations_found",
                reason="Answer has no citations — routing to attorney review",
            )
            return {
                "routing_decision": "ATTORNEY_REVIEW",
                "confidence": 0.0,
            }

        # Build verification context
        citation_text = "\n".join(
            f"- Claim: {c.get('claim', 'N/A')}\n  Source: {c.get('document_title', 'N/A')}"
            for c in citations
        )

        source_text = "\n".join(
            f"[{d.get('document_id', 'N/A')}] {d.get('title', 'N/A')}:\n{d.get('content', '')[:500]}\n"
            for d in documents[:5]
        )

        user_content = (
            f"Answer:\n{draft}\n\n"
            f"Citations:\n{citation_text}\n\n"
            f"Source Documents:\n{source_text}\n\n"
            f"Verify each citation. Respond with JSON."
        )

        result = await _call_llm(
            system_prompt=CITATION_VERIFICATION_SYSTEM_PROMPT,
            user_content=user_content,
            model=_FAST_MODEL,
            temperature=0.0,
            max_tokens=1000,
            expect_json=True,
        )

        verification = json.loads(result)
        verified = verification.get("verified", False)
        recommendation = verification.get("recommendation", "ESCALATE")
        confidence = float(verification.get("confidence", 0.0))

        # Update citation verification status
        for citation in citations:
            citation["verified"] = verified

        # If verification fails, route to attorney review
        if recommendation in ("FAIL_FIX", "ESCALATE") or not verified:
            append_trace(
                state=state,
                node="citation_verifier_node",
                decision="citation_verification_failed",
                reason=f"Citation verification: {recommendation}, confidence={confidence:.2f}",
                metadata={
                    "verified": verified,
                    "issues": verification.get("issues", []),
                    "recommendation": recommendation,
                },
            )
            return {
                "routing_decision": "ATTORNEY_REVIEW",
                "confidence": confidence * 0.5,  # Penalize for failed verification
                "citations": citations,
            }

        append_trace(
            state=state,
            node="citation_verifier_node",
            decision="citations_verified",
            reason=f"All citations verified, confidence={confidence:.2f}",
            metadata={"citation_count": len(citations)},
        )

        return {
            "confidence": confidence,
            "citations": citations,
        }

    except Exception as exc:
        logger.error("citation_verifier_node failed: %s", exc)

        append_trace(
            state=state,
            node="citation_verifier_node",
            decision="verification_error",
            reason=f"Citation verification error: {exc}. Escalating.",
            metadata={"error": str(exc)},
        )

        return {
            "routing_decision": "ATTORNEY_REVIEW",
            "confidence": 0.0,
        }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 7: ESCALATION ROUTER
# ═══════════════════════════════════════════════════════════════════════════


async def escalation_router_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Create an attorney review item for escalated questions.

    Called when the routing decision is ATTORNEY_REVIEW. Creates a review
    queue item and prepares a summary for the attorney.

    Args:
        state: Current pipeline state.

    Returns:
        Dict with 'review_item_id' and updated 'trace_log'.
    """
    logger.info(
        "escalation_router_node: creating review item for thread=%s",
        state.get("thread_id"),
    )

    try:
        from services.review_service import ReviewService

        review_service = ReviewService()

        intake = state.get("intake_packet", {}) or {}
        retrieval = state.get("retrieval_packet", {}) or {}
        documents = retrieval.get("documents", [])

        # Build escalation summary
        summary_prompt = (
            f"User Query: {intake.get('normalized_query', state['message'])}\n"
            f"Classification: {state.get('routing_decision')}\n"
            f"Confidence: {state.get('confidence', 0)}\n"
            f"Reason: {state.get('routing_decision')}\n"
            f"Retrieved Documents: {len(documents)}\n"
            f"AI Draft: {state.get('draft_response', 'None')[:500] if state.get('draft_response') else 'None'}"
        )

        summary_result = await _call_llm(
            system_prompt=ESCALATION_SYSTEM_PROMPT,
            user_content=summary_prompt,
            model=_FAST_MODEL,
            temperature=0.1,
            max_tokens=800,
            expect_json=True,
        )

        summary = json.loads(summary_result)

        # Create the review item
        review_item = await review_service.create_review_item(
            thread_id=state["thread_id"],
            user_id=state["user_id"],
            client_id=state["client_id"],
            original_query=intake.get("normalized_query", state["message"]),
            ai_draft=state.get("draft_response"),
            citations=state.get("citations"),
            classification=state.get("routing_decision"),
            routing_reason=state.get("routing_decision"),
            risk_flags=intake.get("sensitivity_flags", []),
            matter_id=state.get("matter_id"),
            org_id=state.get("org_id"),
            priority=_map_urgency_to_priority(summary.get("urgency", "MEDIUM")),
        )

        append_trace(
            state=state,
            node="escalation_router_node",
            decision="review_item_created",
            reason=f"Created review item {review_item.id} with priority {review_item.priority.value}",
            metadata={
                "review_item_id": review_item.id,
                "priority": review_item.priority.value,
                "urgency": summary.get("urgency"),
                "escalation_reason": summary.get("escalation_reason"),
            },
        )

        return {"review_item_id": review_item.id}

    except Exception as exc:
        logger.error("escalation_router_node failed: %s", exc)

        append_trace(
            state=state,
            node="escalation_router_node",
            decision="escalation_failed",
            reason=f"Failed to create review item: {exc}",
            metadata={"error": str(exc)},
        )

        # Even if escalation fails, we still mark it as escalated
        return {
            "review_item_id": f"failed-{state.get('thread_id', 'unknown')}",
            "error": f"Escalation creation failed: {exc}",
        }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 8: ERROR HANDLER
# ═══════════════════════════════════════════════════════════════════════════


async def error_handler_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Handle pipeline failures gracefully.

    Generates a safe error message and logs the failure.

    Args:
        state: Current pipeline state with error information.

    Returns:
        Dict with safe error response and updated 'trace_log'.
    """
    logger.info("error_handler_node: handling error for thread=%s", state.get("thread_id"))

    error = state.get("error", "Unknown error")
    thread_id = state.get("thread_id", "unknown")

    # Generate a safe error reference
    import hashlib

    error_ref = f"CB-ERR-{hashlib.sha256(error.encode()).hexdigest()[:8].upper()}"

    # Generate professional error message
    try:
        error_msg = await _call_llm(
            system_prompt=ERROR_RESPONSE_PROMPT,
            user_content=f"Error: {error}\nReference: {error_ref}",
            model=_FAST_MODEL,
            temperature=0.1,
            max_tokens=300,
        )
    except Exception:
        # Fallback if even the error LLM fails
        error_msg = (
            "I apologize, but I encountered an issue processing your request. "
            "Your question has been forwarded to the legal team and will be "
            f"reviewed promptly. Reference: {error_ref}"
        )

    append_trace(
        state=state,
        node="error_handler_node",
        decision="error_handled",
        reason=f"Pipeline error handled: {error[:200]}",
        metadata={
            "error": error,
            "error_ref": error_ref,
            "thread_id": thread_id,
        },
    )

    return {
        "draft_response": error_msg,
        "routing_decision": "ERROR",
        "review_item_id": error_ref,
        "confidence": 0.0,
    }


# ═══════════════════════════════════════════════════════════════════════════
#  NODE 9: CLARIFICATION REQUEST
# ═══════════════════════════════════════════════════════════════════════════


async def clarification_node(state: CounselBridgeState) -> Dict[str, Any]:
    """Generate a clarification request message.

    Called when the routing decision is CLARIFICATION.

    Args:
        state: Current pipeline state with missing_info.

    Returns:
        Dict with clarification 'draft_response'.
    """
    logger.info("clarification_node: requesting clarification for thread=%s", state.get("thread_id"))

    missing = state.get("missing_info", []) or []

    try:
        user_content = (
            f"Original question: {state.get('message')}\n"
            f"Missing information: {', '.join(missing)}"
        )

        result = await _call_llm(
            system_prompt=CLARIFICATION_PROMPT,
            user_content=user_content,
            model=_FAST_MODEL,
            temperature=0.2,
            max_tokens=500,
            expect_json=True,
        )

        parsed = json.loads(result)
        clarification_msg = parsed.get("clarification_message", "")

    except Exception as exc:
        logger.warning("clarification_node LLM failed: %s", exc)
        # Build simple clarification message
        clarification_msg = "I'd be happy to help, but I need a bit more information:\n\n"
        for i, item in enumerate(missing, 1):
            clarification_msg += f"{i}. {item}\n"

    append_trace(
        state=state,
        node="clarification_node",
        decision="clarification_requested",
        reason=f"Requested clarification on {len(missing)} points",
        metadata={"missing_info": missing},
    )

    return {"draft_response": clarification_msg}


# ═══════════════════════════════════════════════════════════════════════════
#  UTILITY FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════


def _extract_citations_from_answer(
    answer: str, documents: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Extract citation references from the generated answer.

    Scans for [Source: ...] patterns and maps them to document metadata.

    Args:
        answer: Generated answer text.
        documents: Source documents for verification.

    Returns:
        List of citation dicts.
    """
    import re

    citations = []
    doc_lookup = {d.get("title", "").lower(): d for d in documents}
    doc_lookup.update({d.get("document_id", "").lower(): d for d in documents})

    # Pattern: [Source: Title, Section]
    for match in re.finditer(r'\[Source:\s*([^,\]]+)(?:,\s*([^\]]*))?\]', answer):
        title = match.group(1).strip()
        section = match.group(2).strip() if match.group(2) else None

        matched_doc = None
        title_lower = title.lower()
        for key, doc in doc_lookup.items():
            if title_lower in key or key in title_lower:
                matched_doc = doc
                break

        citations.append(
            {
                "claim": answer[max(0, match.start() - 80) : match.start()].strip(),
                "document_id": matched_doc.get("document_id", "unknown") if matched_doc else "unknown",
                "document_title": matched_doc.get("title", title) if matched_doc else title,
                "section": section,
                "page": matched_doc.get("page") if matched_doc else None,
                "verified": matched_doc is not None,
                "excerpt": matched_doc.get("content", "")[:200] if matched_doc else "",
            }
        )

    return citations


def _map_urgency_to_priority(urgency: str) -> str:
    """Map escalation urgency to review priority."""
    mapping = {
        "CRITICAL": "CRITICAL",
        "HIGH": "HIGH",
        "MEDIUM": "MEDIUM",
        "LOW": "LOW",
    }
    return mapping.get(urgency.upper(), "MEDIUM")


# ── Node registry ──────────────────────────────────────────────────────────

NODE_REGISTRY = {
    "intake_node": intake_node,
    "scope_permission_node": scope_permission_node,
    "retrieval_node": retrieval_node,
    "classification_node": classification_node,
    "answer_drafting_node": answer_drafting_node,
    "citation_verifier_node": citation_verifier_node,
    "escalation_router_node": escalation_router_node,
    "error_handler_node": error_handler_node,
    "clarification_node": clarification_node,
}
