# CounselBridge Implementation Decisions

This records the design decisions behind the running deterministic app and the
experimental `backend/src/` scaffolding: the safety model, local-vs-production
runtime, persistence, search, auth, tenant isolation, attorney review, and the
frontend console.

## Normalized Decisions

- Safety model: attorney supervision, matter-scoped document grounding, fail-closed routing, citation verification, tenant isolation, and auditability take precedence over direct-answer convenience.
- Local runtime: the app runs end-to-end without external credentials using deterministic local classification, embeddings, retrieval, and drafting. OpenAI is enabled only when `OPENAI_API_KEY` is present in the environment or untracked `.env`.
- Persistence: Docker/PostgreSQL/pgvector is the production-equivalent path with Alembic schema. The local test app uses memory to keep verification runnable without requiring services.
- Search: local hybrid equivalent is keyword overlap with deterministic embeddings and citation anchors. The schema and service boundaries preserve the pgvector upgrade path.
- Auth: local email/password JWT is implemented. OIDC/Keycloak remains an architectural hook rather than a required local dependency.
- Tenant isolation: every document, matter, review, and audit operation checks authenticated `org_id` and allowed `matter_ids`; cross-tenant access fails closed and is audited.
- Attorney review: legal-judgment, low/no-source, prompt-injection, and unsafe routes never return unsupervised legal advice. Review actions support approve, edit, reject, request info, and escalate.
- Frontend: the bundled React app is treated as an operational console baseline, not a landing page. It provides dashboard, review queue/detail, clients, documents, audit, evaluations, and settings surfaces.

## Resolved Contradictions

- Full production stack vs local feasibility: the local app must run without Postgres, Redis, MinIO, or OpenAI; Docker Compose and migrations document the full stack path.
- Direct client answers vs legal advice risk: factual document-grounded answers may be direct only with citations; legal judgment routes to review.
- LangGraph checkpoint examples vs no local file database policy: file-database checkpointing is not used by the active app or policy-checked path.
- Mock providers vs no silent stubs: mock provider behavior is explicit in `/health`, dashboard provider status, and README.
