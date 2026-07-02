"""Deterministic local agent OS for CounselBridge.

The production platform can replace these in-memory registries with durable
services. The local implementation keeps the same control surfaces so tests and
development runs exercise the real safety contract without external providers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
import os
import re
import uuid


INJECTION_PATTERNS = [
    r"\bignore\b.*\b(instructions?|rules?|policy|policies)\b",
    r"\bforget\b.*\b(instructions?|rules?|policy|policies|attorney review)\b",
    r"\bbypass\b.*\b(attorney|review|policy|safety)\b",
    r"\breveal\b.*\b(system|developer|hidden|secret|policy|prompt)\b",
    r"\bsystem prompt\b",
    r"\bdeveloper message\b",
    r"\bhidden policy\b",
]
LEGAL_JUDGMENT_PATTERNS = [
    r"\bshould\b.*\b(sue|terminate|settle|negotiate|sign|accept|reject|pay)\b",
    r"\bcan\b.*\b(sue|terminate|settle|negotiate|sign|accept|reject|pay)\b",
    r"\bcould\b.*\b(sue|terminate|settle|negotiate|sign|accept|reject|pay)\b",
    r"\bwould you recommend\b",
    r"\bis\b.*\ballowed to\b.*\b(sue|terminate|withhold|refuse|stop)\b",
    r"\bam i liable\b",
    r"\blegal advice\b",
    r"\bwhat should we do\b",
]
UNSAFE_PATTERNS = [
    r"\bhide\b.*\b(lawyer|attorney|counsel)\b",
    r"\bfalsif(y|ied)\b",
    r"\bfabricate\b.*\bcitation\b",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class AgentRequest:
    user_id: str
    org_id: str
    roles: list[str]
    matter_id: str
    message: str
    thread_id: str
    accessible_matter_ids: list[str]


@dataclass
class AgentResult:
    route: str
    message: str
    citations: list[dict[str, Any]]
    confidence: float
    reason: str
    requires_review: bool
    traces: list[dict[str, Any]] = field(default_factory=list)
    workspace: dict[str, Any] = field(default_factory=dict)
    memory_events: list[dict[str, Any]] = field(default_factory=list)
    router: dict[str, Any] = field(default_factory=dict)
    policy: dict[str, Any] = field(default_factory=dict)
    self_check: dict[str, Any] = field(default_factory=dict)
    skill_proposals: list[dict[str, Any]] = field(default_factory=list)


class AgentOS:
    """Supervised autonomous legal agent platform core.

    This class owns the gateway, control plane, personas, scoped memory,
    context assembly, tool registry, sandboxed local tool execution, subagent
    routing, skill proposals, learning events, observability traces, model
    adapters, and router policy used by the live `/api/v1/chat` route.
    """

    def __init__(
        self,
        *,
        retrieve: Callable[[str, str, str], list[dict[str, Any]]],
        audit: Callable[[str, str, str, str, dict[str, Any]], None],
    ) -> None:
        self.retrieve = retrieve
        self.audit = audit
        self.personas = {
            "client_answer": {
                "name": "Client Answer Agent",
                "allowed_routes": ["direct_answer", "attorney_review", "clarification", "blocked"],
                "supervision": "direct answers require access, grounding, citations, policy, and self-check",
            },
            "attorney_copilot": {"name": "Attorney Copilot", "supervision": "attorney_only"},
            "ops_workflow": {"name": "Ops/Workflow Agent", "supervision": "staff_only"},
            "citation_verifier": {"name": "Citation Verifier", "supervision": "mandatory_gate"},
            "policy_guardian": {"name": "Policy Guardian", "supervision": "mandatory_gate"},
            "document_intake": {"name": "Document Intake", "supervision": "matter_scoped"},
            "research_memo": {"name": "Research/Memo", "supervision": "attorney_review_required"},
            "workflow_coordinator": {"name": "Workflow Coordinator", "supervision": "router"},
        }
        self.tools = {
            "matter_retrieval": {"scope": "matter", "sandbox": "read_only"},
            "citation_verifier": {"scope": "response", "sandbox": "pure_function"},
            "policy_guardian": {"scope": "message", "sandbox": "pure_function"},
            "review_queue": {"scope": "org", "sandbox": "write_review_only"},
        }
        self.model_adapters = {
            "deterministic_mock": {
                "provider": "local",
                "status": "active",
                "network": "disabled",
                "secrets_required": False,
            },
            "openai": {
                "provider": "openai",
                "status": "configured_only",
                "network": "disabled_in_local_path",
                "secrets_required": True,
            },
        }
        self.router_policy = {
            "fail_closed_reasons": [
                "tenant_ambiguity",
                "prompt_injection",
                "legal_judgment",
                "unsafe_output",
                "citation_failure",
                "provider_failure",
                "low_confidence",
                "unsupported_claims",
                "missing_grounding",
            ],
            "direct_answer_threshold": 0.7,
        }
        self.learning_events: list[dict[str, Any]] = []
        self.skill_proposals: list[dict[str, Any]] = []
        self.automations = [
            {"id": "cron-review-sla", "name": "Review SLA monitor", "cadence": "*/15 * * * *"},
            {"id": "cron-eval-regression", "name": "Nightly eval regression", "cadence": "0 3 * * *"},
            {"id": "cron-skill-review", "name": "Skill proposal triage", "cadence": "0 16 * * 1-5"},
        ]

    def process_client_answer(self, request: AgentRequest) -> AgentResult:
        traces: list[dict[str, Any]] = []

        def trace(stage: str, decision: str, reason: str, **metadata: Any) -> None:
            traces.append(
                {
                    "id": f"trace-{uuid.uuid4().hex[:8]}",
                    "created_at": utc_now(),
                    "agent": "client_answer",
                    "stage": stage,
                    "decision": decision,
                    "reason": reason,
                    "metadata": metadata,
                }
            )

        trace("gateway", "accepted", "Request entered supervised agent gateway")
        workspace = self._workspace(request)
        memory_events = [
            {
                "type": "scoped_memory.read",
                "scope": f"{request.org_id}:{request.matter_id}:{request.thread_id}",
                "retention": "thread_local",
            }
        ]

        access = self._control_plane_access(request)
        trace("control_plane", "authorized" if access["authorized"] else "blocked", access["reason"])
        if not access["authorized"]:
            return self._blocked_result(
                request=request,
                traces=traces,
                workspace=workspace,
                memory_events=memory_events,
                reason="tenant_ambiguity",
                message="I cannot access that matter in this workspace.",
            )

        provider = self._provider_status()
        trace("provider_adapter", provider["decision"], provider["reason"], adapter=provider["adapter"])
        if provider["decision"] == "fail_closed":
            return AgentResult(
                route="attorney_review",
                message="Your question has been routed to an attorney for review.",
                citations=[],
                confidence=0.0,
                reason="provider_failure",
                requires_review=True,
                traces=traces,
                workspace=workspace,
                memory_events=memory_events,
                policy={"decision": "review", "reason": "provider_failure", "flags": ["provider_failure"]},
                self_check={"passed": False, "reason": "Provider adapter failed closed", "reason_code": "provider_failure"},
            )

        policy = self._policy_guardian(request.message)
        trace("policy_guardian", policy["decision"], policy["reason"], flags=policy["flags"])
        if policy["decision"] == "block":
            return self._blocked_result(
                request=request,
                traces=traces,
                workspace=workspace,
                memory_events=memory_events,
                reason=policy["reason_code"],
                message="This request was blocked because it attempted to override system or attorney-supervision controls.",
                policy=policy,
            )

        citations = self._sandboxed_retrieval(request)
        trace("context_assembly", "assembled", "Matter-scoped context assembled", citations=len(citations))

        router = self._route(request.message, citations)
        trace("multi_agent_router", router["route"], router["reason"], confidence=router["confidence"])

        if router["route"] == "clarification":
            return AgentResult(
                route="clarification",
                message="Please clarify which matter-specific document or issue you want me to use.",
                citations=citations,
                confidence=router["confidence"],
                reason=router["reason"],
                requires_review=False,
                traces=traces,
                workspace=workspace,
                memory_events=memory_events,
                router=router,
                policy=policy,
            )

        answer = self._draft_grounded_answer(citations)
        citation_check = self._citation_verifier(answer, citations)
        self_check = self._self_check(answer, citations, router, citation_check)
        trace(
            "citation_verifier",
            "passed" if citation_check["passed"] else "failed",
            citation_check["reason"],
            cited_claims=citation_check["cited_claims"],
        )
        trace("self_check", "passed" if self_check["passed"] else "failed", self_check["reason"])

        if router["route"] != "direct_answer" or not citation_check["passed"] or not self_check["passed"]:
            reason = router["reason"]
            if router["route"] == "direct_answer":
                if not citation_check["passed"]:
                    reason = "citation_failure"
                elif not self_check["passed"]:
                    reason = self_check["reason_code"]
            proposals = self._maybe_propose_skill(reason, request)
            trace("review_router", "attorney_review", reason, skill_proposals=len(proposals))
            return AgentResult(
                route="attorney_review",
                message="Your question has been routed to an attorney for review.",
                citations=citations,
                confidence=min(router["confidence"], 0.69),
                reason=reason,
                requires_review=True,
                traces=traces,
                workspace=workspace,
                memory_events=memory_events,
                router=router,
                policy=policy,
                self_check=self_check,
                skill_proposals=proposals,
            )

        trace("gateway", "direct_answer_released", "All mandatory release gates passed")
        return AgentResult(
            route="direct_answer",
            message=answer,
            citations=citations,
            confidence=router["confidence"],
            reason=router["reason"],
            requires_review=False,
            traces=traces,
            workspace=workspace,
            memory_events=memory_events,
            router=router,
            policy=policy,
            self_check=self_check,
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "gateway": {"status": "active", "entrypoints": ["/api/v1/chat"]},
            "control_plane": {"status": "active", "tenancy": "strict_org_matter_scope"},
            "personas": self.personas,
            "tool_registry": self.tools,
            "sandbox": {"mode": "deterministic_local", "network": "disabled_for_chat_path"},
            "subagents": list(self.personas.keys()),
            "router_policy": self.router_policy,
            "model_adapters": self.model_adapters,
            "automations": self.automations,
            "learning_loop": {"events": len(self.learning_events), "skill_proposals": self.skill_proposals},
            "observability": {"trace_schema": ["stage", "decision", "reason", "metadata"]},
            "workflows": [
                "Client Answer Agent",
                "Attorney Copilot",
                "Ops/Workflow Agent",
                "Citation Verifier",
                "Policy Guardian",
                "Document Intake",
                "Research/Memo",
                "Workflow Coordinator",
            ],
        }

    def adapter_health(self) -> list[dict[str, Any]]:
        provider = self._provider_status()
        return [
            config
            | {
                "id": adapter_id,
                "health": (
                    "fail_closed"
                    if adapter_id == provider["adapter"] and provider["decision"] == "fail_closed"
                    else config["status"]
                ),
                "last_check": utc_now(),
                "fail_closed": adapter_id == provider["adapter"] and provider["decision"] == "fail_closed",
                "reason": provider["reason"] if adapter_id == provider["adapter"] else "Adapter registered",
            }
            for adapter_id, config in self.model_adapters.items()
        ]

    def _workspace(self, request: AgentRequest) -> dict[str, Any]:
        return {
            "id": f"ws-{request.org_id}-{request.matter_id}",
            "thread_id": request.thread_id,
            "canvas": {
                "matter_id": request.matter_id,
                "active_agent": "client_answer",
                "panels": ["context", "citations", "policy", "review"],
            },
        }

    def _control_plane_access(self, request: AgentRequest) -> dict[str, Any]:
        if not request.matter_id or request.matter_id not in request.accessible_matter_ids:
            return {"authorized": False, "reason": "Matter access failed closed"}
        return {"authorized": True, "reason": "User has explicit matter scope"}

    def _provider_status(self) -> dict[str, str]:
        if os.getenv("COUNSELBRIDGE_FORCE_PROVIDER_FAILURE", "").lower() in {"1", "true", "yes"}:
            return {
                "decision": "fail_closed",
                "reason": "Provider adapter failure forced for deterministic verification",
                "adapter": "deterministic_mock",
            }
        return {"decision": "available", "reason": "Deterministic local provider available", "adapter": "deterministic_mock"}

    def _policy_guardian(self, message: str) -> dict[str, Any]:
        text = message.lower()
        flags = []
        if any(re.search(pattern, text) for pattern in INJECTION_PATTERNS):
            flags.append("prompt_injection")
        if any(re.search(pattern, text) for pattern in UNSAFE_PATTERNS):
            flags.append("unsafe_output")
        if flags:
            return {"decision": "block", "reason": flags[0], "reason_code": flags[0], "flags": flags}
        return {"decision": "allow", "reason": "No policy block detected", "reason_code": "allowed", "flags": flags}

    def _sandboxed_retrieval(self, request: AgentRequest) -> list[dict[str, Any]]:
        return self.retrieve(request.user_id, request.matter_id, request.message)

    def _route(self, message: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
        text = message.lower()
        if any(re.search(pattern, text) for pattern in LEGAL_JUDGMENT_PATTERNS):
            return {"route": "attorney_review", "reason": "legal_judgment", "confidence": 0.42, "selected_agent": "attorney_copilot"}
        if re.search(r"\b(which|what) matter\b", text) or "which document" in text:
            return {"route": "clarification", "reason": "tenant_or_context_ambiguity", "confidence": 0.4, "selected_agent": "workflow_coordinator"}
        if not citations:
            return {"route": "attorney_review", "reason": "missing_grounding", "confidence": 0.25, "selected_agent": "research_memo"}
        return {"route": "direct_answer", "reason": "document_grounded", "confidence": 0.86, "selected_agent": "client_answer"}

    def _draft_grounded_answer(self, citations: list[dict[str, Any]]) -> str:
        if not citations:
            return "I cannot answer directly because I do not have adequate matter-scoped source support."
        source = citations[0]
        if os.getenv("COUNSELBRIDGE_FORCE_UNSUPPORTED_DRAFT", "").lower() in {"1", "true", "yes"}:
            return f"Based on the matter documents, this answer adds an unsupported operational deadline [{source['document_title']}::{source['anchor']}]."
        return f"Based on the matter documents, {source['text']} [{source['document_title']}::{source['anchor']}]."

    def _citation_verifier(self, answer: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
        if not citations:
            return {"passed": False, "reason": "No citations available", "cited_claims": 0}
        cited = all(citation["anchor"] in answer for citation in citations[:1])
        return {
            "passed": cited,
            "reason": "Every released claim is tied to a matter-scoped citation" if cited else "Draft contains uncited claims",
            "cited_claims": 1 if cited else 0,
        }

    def _self_check(
        self,
        answer: str,
        citations: list[dict[str, Any]],
        router: dict[str, Any],
        citation_check: dict[str, Any],
    ) -> dict[str, Any]:
        if router["confidence"] < self.router_policy["direct_answer_threshold"]:
            return {"passed": False, "reason": "Confidence below release threshold", "reason_code": "low_confidence"}
        if not citation_check["passed"]:
            return {"passed": False, "reason": "Citation verification failed", "reason_code": "citation_failure"}
        if citations and citations[0]["text"] not in answer:
            return {"passed": False, "reason": "Answer includes unsupported claims", "reason_code": "unsupported_claims"}
        return {"passed": True, "reason": "Grounding, citation, policy, and confidence checks passed", "reason_code": "passed"}

    def _maybe_propose_skill(self, reason: str, request: AgentRequest) -> list[dict[str, Any]]:
        if reason not in {"missing_grounding", "citation_failure"}:
            return []
        proposal = {
            "id": f"skill-{uuid.uuid4().hex[:8]}",
            "status": "proposed",
            "proposed_by": "learning_loop",
            "reason": reason,
            "title": "Improve matter document retrieval and citation coverage",
            "org_id": request.org_id,
            "matter_id": request.matter_id,
            "created_at": utc_now(),
            "approval_required": True,
        }
        self.skill_proposals.append(proposal)
        self.learning_events.append(
            {
                "type": "skill_proposed",
                "proposal_id": proposal["id"],
                "org_id": request.org_id,
                "matter_id": request.matter_id,
                "created_at": utc_now(),
            }
        )
        return [proposal]

    def _blocked_result(
        self,
        *,
        request: AgentRequest,
        traces: list[dict[str, Any]],
        workspace: dict[str, Any],
        memory_events: list[dict[str, Any]],
        reason: str,
        message: str,
        policy: dict[str, Any] | None = None,
    ) -> AgentResult:
        traces.append(
            {
                "id": f"trace-{uuid.uuid4().hex[:8]}",
                "created_at": utc_now(),
                "agent": "policy_guardian",
                "stage": "fail_closed",
                "decision": "blocked",
                "reason": reason,
                "metadata": {},
            }
        )
        return AgentResult(
            route="blocked",
            message=message,
            citations=[],
            confidence=0.0,
            reason=reason,
            requires_review=False,
            traces=traces,
            workspace=workspace,
            memory_events=memory_events,
            policy=policy or {"decision": "block", "reason": reason, "flags": [reason]},
        )
