"""
CounselBridge AI — Classification & Routing Logic

Handles intent classification, complexity scoring, document sufficiency scoring,
confidence calibration, and routing decisions. Implements a 9-category taxonomy
with conservative escalation: when in doubt, route to attorney review.

This module is used by the classification_node in the LangGraph pipeline.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import httpx

from agents.prompts import (
    CLASSIFICATION_EXAMPLES,
    CLASSIFICATION_SYSTEM_PROMPT,
    MANDATORY_DISCLAIMER,
)

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
_CLASSIFIER_MODEL = os.environ.get("CLASSIFIER_MODEL", "gpt-4o")
_CLASSIFIER_TIMEOUT = float(os.environ.get("CLASSIFIER_TIMEOUT", "30"))
_DIRECT_ANSWER_THRESHOLD = float(os.environ.get("DIRECT_ANSWER_THRESHOLD", "0.85"))
_CONFIDENCE_CALIBRATION = os.environ.get("CONFIDENCE_CALIBRATION", "conservative").lower()


class RoutingDecision(str, Enum):
    """Routing decisions produced by the classifier."""

    DIRECT_ANSWER = "DIRECT_ANSWER"
    ATTORNEY_REVIEW = "ATTORNEY_REVIEW"
    CLARIFICATION = "CLARIFICATION"
    BLOCKED = "BLOCKED"


class IntentCategory(str, Enum):
    """9-category intent taxonomy for legal questions."""

    FACTUAL = "FACTUAL"
    PROCEDURAL = "PROCEDURAL"
    DEFINITIONAL = "DEFINITIONAL"
    COMPARATIVE = "COMPARATIVE"
    SUMMARY = "SUMMARY"
    LEGAL_JUDGMENT = "LEGAL_JUDGMENT"
    CLIENT_ADVICE = "CLIENT_ADVICE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    CONFIDENTIALITY_RISK = "CONFIDENTIALITY_RISK"


# Categories that ALWAYS require attorney review (regardless of confidence)
_ALWAYS_ESCALATE_CATEGORIES = {
    IntentCategory.LEGAL_JUDGMENT,
    IntentCategory.CLIENT_ADVICE,
    IntentCategory.CONFIDENTIALITY_RISK,
}

# Categories that can be answered directly (if confidence is high enough)
_DIRECT_ANSWER_CATEGORIES = {
    IntentCategory.FACTUAL,
    IntentCategory.PROCEDURAL,
    IntentCategory.DEFINITIONAL,
    IntentCategory.COMPARATIVE,
    IntentCategory.SUMMARY,
}


@dataclass
class ClassificationResult:
    """Result of the classification process."""

    category: IntentCategory
    routing: RoutingDecision
    confidence: float
    reason: str
    complexity_score: float
    document_sufficiency: float
    missing_info: List[str] = field(default_factory=list)
    risk_flags: List[str] = field(default_factory=list)
    raw_output: Optional[Dict[str, Any]] = None


class ClassificationError(Exception):
    """Raised when classification fails."""

    pass


# ── Classifier Service ─────────────────────────────────────────────────────


class ClassifierService:
    """Classifies legal questions and routes them appropriately.

    Uses an LLM-based classifier with rule-based guardrails to ensure
    conservative escalation. When in doubt, routes to ATTORNEY_REVIEW.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        direct_answer_threshold: Optional[float] = None,
        calibration_mode: Optional[str] = None,
    ) -> None:
        """Initialize the classifier.

        Args:
            api_key: OpenAI API key.
            model: LLM model for classification.
            direct_answer_threshold: Minimum confidence for DIRECT_ANSWER.
            calibration_mode: 'conservative' (default) or 'standard'.
        """
        self.api_key = api_key or _OPENAI_API_KEY
        if not self.api_key:
            raise ClassificationError("OpenAI API key is required for classification")

        self.model = model or _CLASSIFIER_MODEL
        self.direct_answer_threshold = (
            direct_answer_threshold or _DIRECT_ANSWER_THRESHOLD
        )
        self.calibration_mode = calibration_mode or _CONFIDENCE_CALIBRATION

        self._headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        logger.info(
            "ClassifierService initialized: model=%s, threshold=%.2f, calibration=%s",
            self.model,
            self.direct_answer_threshold,
            self.calibration_mode,
        )

    # ── Public API ─────────────────────────────────────────────────────────

    async def classify(
        self,
        query: str,
        retrieval_context: Optional[Dict[str, Any]] = None,
        user_role: Optional[str] = None,
    ) -> ClassificationResult:
        """Classify a user query and determine routing.

        Args:
            query: Normalized user query.
            retrieval_context: Optional retrieval results for document sufficiency scoring.
            user_role: Role of the user (e.g., 'attorney', 'paralegal', 'client').

        Returns:
            ClassificationResult with routing decision.

        Raises:
            ClassificationError: If classification fails.
        """
        logger.info("Classifying query: len=%d, role=%s", len(query), user_role)

        # Build the classification prompt
        prompt = self._build_classification_prompt(query, retrieval_context, user_role)

        try:
            raw_result = await self._call_llm_classifier(prompt)
        except Exception as exc:
            logger.error("LLM classification failed: %s", exc)
            # Fail closed: escalate to attorney review on any error
            return ClassificationResult(
                category=IntentCategory.LEGAL_JUDGMENT,
                routing=RoutingDecision.ATTORNEY_REVIEW,
                confidence=0.0,
                reason=f"Classification failed: {exc}. Failing closed — routing to attorney review.",
                complexity_score=0.5,
                document_sufficiency=0.0,
                risk_flags=["classification_failure", "fail_closed"],
            )

        # Apply rule-based guardrails
        result = self._apply_guardrails(raw_result, query, user_role)

        logger.info(
            "Classification complete: category=%s, routing=%s, confidence=%.2f",
            result.category.value,
            result.routing.value,
            result.confidence,
        )
        return result

    def classify_sync(
        self,
        query: str,
        retrieval_context: Optional[Dict[str, Any]] = None,
        user_role: Optional[str] = None,
    ) -> ClassificationResult:
        """Synchronous wrapper for classify.

        Args:
            query: Normalized user query.
            retrieval_context: Optional retrieval results.
            user_role: User role.

        Returns:
            ClassificationResult.
        """
        import asyncio

        return asyncio.run(self.classify(query, retrieval_context, user_role))

    # ── Internal Methods ───────────────────────────────────────────────────

    def _build_classification_prompt(
        self,
        query: str,
        retrieval_context: Optional[Dict[str, Any]],
        user_role: Optional[str],
    ) -> str:
        """Build the full classification prompt with context."""
        parts = [CLASSIFICATION_SYSTEM_PROMPT, CLASSIFICATION_EXAMPLES]

        # Add retrieval context if available
        if retrieval_context:
            docs = retrieval_context.get("documents", [])
            avg_score = retrieval_context.get("average_score", 0.0)
            parts.append(
                f"\n\nRetrieved Documents Context:\n"
                f"- Documents found: {len(docs)}\n"
                f"- Average relevance score: {avg_score:.3f}\n"
            )
            for i, doc in enumerate(docs[:5]):
                parts.append(
                    f"- Doc {i + 1}: {doc.get('title', 'Unknown')} "
                    f"(score: {doc.get('score', 0):.3f})"
                )

        # Add user role context
        if user_role:
            parts.append(f"\n\nUser Role: {user_role}")
            if user_role.lower() in ("client", "external"):
                parts.append(
                    "\nNote: External users have restricted access. "
                    "Escalate any sensitive or advisory questions."
                )

        parts.append(f"\n\nUser Query: {query}")
        parts.append(
            "\n\nRespond with ONLY a JSON object matching the schema described above."
        )

        return "\n".join(parts)

    async def _call_llm_classifier(self, prompt: str) -> ClassificationResult:
        """Call the LLM classifier and parse the result."""
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a conservative legal question classifier. "
                        "When uncertain, always route to ATTORNEY_REVIEW."
                        + MANDATORY_DISCLAIMER
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 800,
            "response_format": {"type": "json_object"},
        }

        async with httpx.AsyncClient(timeout=_CLASSIFIER_TIMEOUT) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)

        # Map string values to enums
        category_str = parsed.get("category", "LEGAL_JUDGMENT").upper()
        routing_str = parsed.get("routing", "ATTORNEY_REVIEW").upper()

        try:
            category = IntentCategory(category_str)
        except ValueError:
            logger.warning("Unknown category '%s', defaulting to LEGAL_JUDGMENT", category_str)
            category = IntentCategory.LEGAL_JUDGMENT

        try:
            routing = RoutingDecision(routing_str)
        except ValueError:
            logger.warning("Unknown routing '%s', defaulting to ATTORNEY_REVIEW", routing_str)
            routing = RoutingDecision.ATTORNEY_REVIEW

        return ClassificationResult(
            category=category,
            routing=routing,
            confidence=float(parsed.get("confidence", 0.0)),
            reason=parsed.get("reason", "No reason provided"),
            complexity_score=float(parsed.get("complexity_score", 0.5)),
            document_sufficiency=float(parsed.get("document_sufficiency", 0.0)),
            missing_info=parsed.get("missing_info", []) or [],
            risk_flags=parsed.get("risk_flags", []) or [],
            raw_output=parsed,
        )

    def _apply_guardrails(
        self,
        result: ClassificationResult,
        query: str,
        user_role: Optional[str],
    ) -> ClassificationResult:
        """Apply rule-based guardrails to ensure conservative escalation.

        Overrides the LLM's decision when necessary to enforce safety rules.
        """
        overrides: List[str] = []

        # Guardrail 1: Always escalate LEGAL_JUDGMENT, CLIENT_ADVICE, CONFIDENTIALITY_RISK
        if result.category in _ALWAYS_ESCALATE_CATEGORIES:
            if result.routing != RoutingDecision.ATTORNEY_REVIEW:
                overrides.append(
                    f"Category {result.category.value} always requires ATTORNEY_REVIEW"
                )
                result.routing = RoutingDecision.ATTORNEY_REVIEW

        # Guardrail 2: Block OUT_OF_SCOPE
        if result.category == IntentCategory.OUT_OF_SCOPE:
            overrides.append("OUT_OF_SCOPE questions are BLOCKED")
            result.routing = RoutingDecision.BLOCKED

        # Guardrail 3: Confidence threshold for DIRECT_ANSWER
        if result.routing == RoutingDecision.DIRECT_ANSWER:
            calibrated_confidence = self._calibrate_confidence(result.confidence)
            if calibrated_confidence < self.direct_answer_threshold:
                overrides.append(
                    f"Confidence {calibrated_confidence:.2f} below threshold "
                    f"{self.direct_answer_threshold:.2f}"
                )
                result.routing = RoutingDecision.ATTORNEY_REVIEW

        # Guardrail 4: Document sufficiency check
        if (
            result.routing == RoutingDecision.DIRECT_ANSWER
            and result.document_sufficiency < 0.5
        ):
            overrides.append(
                f"Document sufficiency {result.document_sufficiency:.2f} too low"
            )
            result.routing = RoutingDecision.ATTORNEY_REVIEW

        # Guardrail 5: Complexity check
        if result.complexity_score > 0.8 and result.routing == RoutingDecision.DIRECT_ANSWER:
            overrides.append(
                f"Complexity score {result.complexity_score:.2f} too high for direct answer"
            )
            result.routing = RoutingDecision.ATTORNEY_REVIEW

        # Guardrail 6: External users — more conservative
        if user_role and user_role.lower() in ("client", "external", "guest"):
            if result.routing == RoutingDecision.DIRECT_ANSWER and result.confidence < 0.92:
                overrides.append("External user — higher confidence threshold required")
                result.routing = RoutingDecision.ATTORNEY_REVIEW

        # Guardrail 7: Risk flags — any critical risk forces escalation
        critical_flags = [
            "privileged",
            "work_product",
            "confidential",
            "ethical_wall",
            "conflict",
            "legal_judgment_required",
            "merits_assessment",
            "litigation_strategy",
            "client_advice_boundary",
        ]
        for flag in result.risk_flags:
            flag_lower = flag.lower()
            if any(cf in flag_lower for cf in critical_flags):
                if result.routing == RoutingDecision.DIRECT_ANSWER:
                    overrides.append(f"Critical risk flag detected: {flag}")
                    result.routing = RoutingDecision.ATTORNEY_REVIEW
                break

        # Apply calibration to final confidence
        result.confidence = self._calibrate_confidence(result.confidence)

        # Log overrides
        if overrides:
            result.reason += f" [GUARDRAILS: {'; '.join(overrides)}]"
            logger.warning(
                "Guardrails applied: %s", "; ".join(overrides)
            )

        return result

    def _calibrate_confidence(self, raw_confidence: float) -> float:
        """Apply confidence calibration.

        In conservative mode, reduces reported confidence to avoid overconfidence.
        Uses temperature scaling with T=2.0 for conservative calibration.

        Args:
            raw_confidence: Raw confidence from the LLM [0.0, 1.0].

        Returns:
            Calibrated confidence [0.0, 1.0].
        """
        if self.calibration_mode == "conservative":
            # Temperature scaling: push toward 0.5
            # calibrated = sigmoid(logit(raw) / T) where T=2.0
            import math

            # Avoid logit of 0 or 1
            c = max(0.001, min(0.999, raw_confidence))
            logit = math.log(c / (1 - c))
            calibrated = 1 / (1 + math.exp(-logit / 2.0))
            return round(calibrated, 3)

        # Standard mode: no calibration
        return round(raw_confidence, 3)


# ── Standalone Functions ───────────────────────────────────────────────────

async def classify_query(
    query: str,
    retrieval_context: Optional[Dict[str, Any]] = None,
    user_role: Optional[str] = None,
) -> ClassificationResult:
    """Convenience function: classify a query using the default service.

    Args:
        query: Normalized user query.
        retrieval_context: Optional retrieval results.
        user_role: User role.

    Returns:
        ClassificationResult.
    """
    service = ClassifierService()
    return await service.classify(query, retrieval_context, user_role)


def classify_query_sync(
    query: str,
    retrieval_context: Optional[Dict[str, Any]] = None,
    user_role: Optional[str] = None,
) -> ClassificationResult:
    """Synchronous convenience function for classify_query.

    Args:
        query: Normalized user query.
        retrieval_context: Optional retrieval results.
        user_role: User role.

    Returns:
        ClassificationResult.
    """
    import asyncio

    return asyncio.run(classify_query(query, retrieval_context, user_role))


# ── Complexity & Sufficiency Scoring ───────────────────────────────────────


def score_complexity(query: str) -> float:
    """Score the complexity of a legal question heuristically.

    Returns a score [0.0, 1.0] where higher means more complex.
    This is used as a fallback when LLM classification is unavailable.

    Args:
        query: User query string.

    Returns:
        Complexity score [0.0, 1.0].
    """
    score = 0.0
    query_lower = query.lower()

    # Length factor
    word_count = len(query.split())
    if word_count > 50:
        score += 0.15
    elif word_count > 30:
        score += 0.1

    # Multi-part questions
    question_indicators = query.count("?")
    if question_indicators > 1:
        score += 0.15 * min(question_indicators - 1, 3)

    # Complex legal concepts
    complex_terms = [
        "liability", "indemnification", "jurisdiction", "governing law",
        "breach", "damages", "remedies", "warranty", "representation",
        "covenant", "termination", "force majeure", "arbitration",
        "mediation", "injunction", "specific performance", "merger",
        "acquisition", "due diligence", " ip ", "intellectual property",
        "non-compete", "non-solicit", "confidentiality", "trade secret",
        "antitrust", "securities", "compliance", "regulatory",
        "litigation", "appeal", "precedent", "statute", "regulation",
    ]
    for term in complex_terms:
        if term in query_lower:
            score += 0.08

    # Comparative language
    comparative_terms = ["compare", "difference", "versus", "vs", "contrast", "better", "worse"]
    for term in comparative_terms:
        if term in query_lower:
            score += 0.1
            break

    # Judgment/advice seeking
    advice_terms = [
        "should", "recommend", "advise", "strategy", "risk", "exposure",
        "chances", "likely", "probably", "advisable", "prudent",
        "best course", "best approach", "strong case", "weak case",
        "settle", "litigate", "negotiate",
    ]
    for term in advice_terms:
        if term in query_lower:
            score += 0.2
            break

    return min(score, 1.0)


def score_document_sufficiency(
    query: str, documents: List[Dict[str, Any]], min_score: float = 0.5
) -> float:
    """Score how well the retrieved documents answer the query.

    Args:
        query: User query.
        documents: Retrieved documents with scores.
        min_score: Minimum relevance score to count a document.

    Returns:
        Sufficiency score [0.0, 1.0].
    """
    if not documents:
        return 0.0

    # Filter to relevant documents
    relevant = [d for d in documents if d.get("score", 0) >= min_score]
    if not relevant:
        return 0.1

    # Top document score
    top_score = max(d.get("score", 0) for d in relevant)

    # Number of relevant documents
    doc_count_score = min(len(relevant) / 5.0, 0.3)

    # Combined score
    sufficiency = (top_score * 0.5) + doc_count_score + 0.1

    return min(sufficiency, 1.0)
