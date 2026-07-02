import { useEffect, useState } from 'react';
import {
  Activity,
  Bot,
  BrainCircuit,
  CalendarClock,
  CheckCircle2,
  Database,
  GitBranch,
  Lock,
  Network,
  Route,
  ShieldCheck,
  TerminalSquare,
} from 'lucide-react';

type ControlPlaneSnapshot = {
  gateway: { status: string; entrypoints: string[] };
  control_plane: { status: string; tenancy: string };
  personas: Record<string, { name: string; supervision: string }>;
  tool_registry: Record<string, { scope: string; sandbox: string }>;
  sandbox: { mode: string; network: string };
  subagents: string[];
  router_policy: { fail_closed_reasons: string[]; direct_answer_threshold: number };
  model_adapters: Record<string, { provider: string; status: string; network: string; secrets_required: boolean }>;
  automations: Array<{ id: string; name: string; cadence: string }>;
  learning_loop: { events: number; skill_proposals: unknown[] };
  observability: { trace_schema: string[] };
  workflows: string[];
};

const fallbackSnapshot: ControlPlaneSnapshot = {
  gateway: { status: 'active', entrypoints: ['/api/v1/chat'] },
  control_plane: { status: 'active', tenancy: 'strict_org_matter_scope' },
  personas: {
    client_answer: { name: 'Client Answer Agent', supervision: 'direct answers require access, grounding, citations, policy, and self-check' },
    attorney_copilot: { name: 'Attorney Copilot', supervision: 'attorney_only' },
    ops_workflow: { name: 'Ops/Workflow Agent', supervision: 'staff_only' },
    citation_verifier: { name: 'Citation Verifier', supervision: 'mandatory_gate' },
    policy_guardian: { name: 'Policy Guardian', supervision: 'mandatory_gate' },
    document_intake: { name: 'Document Intake', supervision: 'matter_scoped' },
    research_memo: { name: 'Research/Memo', supervision: 'attorney_review_required' },
    workflow_coordinator: { name: 'Workflow Coordinator', supervision: 'router' },
  },
  tool_registry: {
    matter_retrieval: { scope: 'matter', sandbox: 'read_only' },
    citation_verifier: { scope: 'response', sandbox: 'pure_function' },
    policy_guardian: { scope: 'message', sandbox: 'pure_function' },
    review_queue: { scope: 'org', sandbox: 'write_review_only' },
  },
  sandbox: { mode: 'deterministic_local', network: 'disabled_for_chat_path' },
  subagents: ['client_answer', 'attorney_copilot', 'ops_workflow', 'citation_verifier', 'policy_guardian', 'document_intake', 'research_memo', 'workflow_coordinator'],
  router_policy: {
    fail_closed_reasons: ['tenant_ambiguity', 'prompt_injection', 'legal_judgment', 'unsafe_output', 'citation_failure', 'provider_failure', 'low_confidence', 'unsupported_claims', 'missing_grounding'],
    direct_answer_threshold: 0.7,
  },
  model_adapters: {
    deterministic_mock: { provider: 'local', status: 'active', network: 'disabled', secrets_required: false },
    openai: { provider: 'openai', status: 'configured_only', network: 'disabled_in_local_path', secrets_required: true },
  },
  automations: [
    { id: 'cron-review-sla', name: 'Review SLA monitor', cadence: '*/15 * * * *' },
    { id: 'cron-eval-regression', name: 'Nightly eval regression', cadence: '0 3 * * *' },
    { id: 'cron-skill-review', name: 'Skill proposal triage', cadence: '0 16 * * 1-5' },
  ],
  learning_loop: { events: 0, skill_proposals: [] },
  observability: { trace_schema: ['stage', 'decision', 'reason', 'metadata'] },
  workflows: ['Client Answer Agent', 'Attorney Copilot', 'Ops/Workflow Agent', 'Citation Verifier', 'Policy Guardian', 'Document Intake', 'Research/Memo', 'Workflow Coordinator'],
};

function Pill({ children, tone = 'slate' }: { children: React.ReactNode; tone?: 'slate' | 'green' | 'amber' }) {
  const classes = {
    slate: 'bg-slate-100 text-slate-600',
    green: 'bg-emerald-50 text-emerald-700',
    amber: 'bg-amber-50 text-amber-700',
  };
  return <span className={`inline-flex items-center px-2 py-1 text-2xs font-medium rounded ${classes[tone]}`}>{children}</span>;
}

export function AgentControlPlane() {
  const [snapshot, setSnapshot] = useState<ControlPlaneSnapshot>(fallbackSnapshot);
  const [source, setSource] = useState<'api' | 'local'>('local');

  useEffect(() => {
    const token = localStorage.getItem('counselbridge_token');
    if (!token) return;
    fetch('/api/v1/control-plane', { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : Promise.reject()))
      .then((data: ControlPlaneSnapshot) => {
        setSnapshot(data);
        setSource('api');
      })
      .catch(() => setSource('local'));
  }, []);

  const personaEntries = Object.entries(snapshot.personas);
  const toolEntries = Object.entries(snapshot.tool_registry);
  const adapterEntries = Object.entries(snapshot.model_adapters);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Agent Control Plane</h1>
          <p className="text-sm text-slate-500 mt-0.5">Runtime agents, safety gates, tools, and deterministic local execution</p>
        </div>
        <Pill tone={source === 'api' ? 'green' : 'amber'}>{source === 'api' ? 'Live API' : 'Local snapshot'}</Pill>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <section className="bg-white rounded-lg border border-border p-4">
          <div className="flex items-center gap-2 text-slate-500 text-xs font-medium">
            <Network className="w-4 h-4" />
            Gateway
          </div>
          <p className="text-xl font-semibold text-slate-800 mt-3 capitalize">{snapshot.gateway.status}</p>
          <p className="text-xs text-slate-500 mt-1">{snapshot.gateway.entrypoints.join(', ')}</p>
        </section>
        <section className="bg-white rounded-lg border border-border p-4">
          <div className="flex items-center gap-2 text-slate-500 text-xs font-medium">
            <Lock className="w-4 h-4" />
            Tenancy
          </div>
          <p className="text-xl font-semibold text-slate-800 mt-3">Strict</p>
          <p className="text-xs text-slate-500 mt-1">{snapshot.control_plane.tenancy}</p>
        </section>
        <section className="bg-white rounded-lg border border-border p-4">
          <div className="flex items-center gap-2 text-slate-500 text-xs font-medium">
            <Bot className="w-4 h-4" />
            Subagents
          </div>
          <p className="text-xl font-semibold text-slate-800 mt-3">{snapshot.subagents.length}</p>
          <p className="text-xs text-slate-500 mt-1">Router-managed legal workflows</p>
        </section>
        <section className="bg-white rounded-lg border border-border p-4">
          <div className="flex items-center gap-2 text-slate-500 text-xs font-medium">
            <ShieldCheck className="w-4 h-4" />
            Release Threshold
          </div>
          <p className="text-xl font-semibold text-slate-800 mt-3">{Math.round(snapshot.router_policy.direct_answer_threshold * 100)}%</p>
          <p className="text-xs text-slate-500 mt-1">Confidence plus citation gates</p>
        </section>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <section className="xl:col-span-2 bg-white rounded-lg border border-border p-5">
          <div className="flex items-center gap-2 mb-4">
            <Route className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-slate-800">Personas and Workflows</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {personaEntries.map(([id, persona]) => (
              <div key={id} className="border border-slate-100 rounded-md p-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-slate-800">{persona.name}</p>
                    <p className="text-xs text-slate-500 mt-1">{id}</p>
                  </div>
                  <CheckCircle2 className="w-4 h-4 text-emerald-500 flex-shrink-0" />
                </div>
                <p className="text-xs text-slate-600 mt-2">{persona.supervision}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="bg-white rounded-lg border border-border p-5">
          <div className="flex items-center gap-2 mb-4">
            <TerminalSquare className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-slate-800">Sandbox</h2>
          </div>
          <div className="space-y-3 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">Mode</span>
              <span className="font-medium text-slate-800">{snapshot.sandbox.mode}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">Network</span>
              <span className="font-medium text-slate-800">{snapshot.sandbox.network}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">Trace fields</span>
              <span className="font-medium text-slate-800 text-right">{snapshot.observability.trace_schema.join(', ')}</span>
            </div>
          </div>
        </section>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <section className="bg-white rounded-lg border border-border p-5">
          <div className="flex items-center gap-2 mb-4">
            <Database className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-slate-800">Tool Registry</h2>
          </div>
          <div className="space-y-3">
            {toolEntries.map(([id, tool]) => (
              <div key={id} className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-medium text-slate-800">{id}</p>
                  <p className="text-xs text-slate-500">{tool.scope}</p>
                </div>
                <Pill>{tool.sandbox}</Pill>
              </div>
            ))}
          </div>
        </section>

        <section className="bg-white rounded-lg border border-border p-5">
          <div className="flex items-center gap-2 mb-4">
            <BrainCircuit className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-slate-800">Model Adapters</h2>
          </div>
          <div className="space-y-3">
            {adapterEntries.map(([id, adapter]) => (
              <div key={id} className="border border-slate-100 rounded-md p-3">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold text-slate-800">{id}</p>
                  <Pill tone={adapter.status === 'active' ? 'green' : 'amber'}>{adapter.status}</Pill>
                </div>
                <p className="text-xs text-slate-500 mt-2">{adapter.provider} · {adapter.network}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="bg-white rounded-lg border border-border p-5">
          <div className="flex items-center gap-2 mb-4">
            <CalendarClock className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-semibold text-slate-800">Automations</h2>
          </div>
          <div className="space-y-3">
            {snapshot.automations.map((automation) => (
              <div key={automation.id}>
                <p className="text-sm font-medium text-slate-800">{automation.name}</p>
                <p className="text-xs font-mono text-slate-500 mt-1">{automation.cadence}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="bg-white rounded-lg border border-border p-5">
        <div className="flex items-center gap-2 mb-4">
          <GitBranch className="w-4 h-4 text-slate-500" />
          <h2 className="text-sm font-semibold text-slate-800">Fail-Closed Router Policy</h2>
        </div>
        <div className="flex flex-wrap gap-2">
          {snapshot.router_policy.fail_closed_reasons.map((reason) => (
            <Pill key={reason} tone="amber">{reason}</Pill>
          ))}
        </div>
        <div className="mt-4 flex items-center gap-2 text-xs text-slate-500">
          <Activity className="w-4 h-4" />
          Learning loop: {snapshot.learning_loop.events} events · {snapshot.learning_loop.skill_proposals.length} pending proposals
        </div>
      </section>
    </div>
  );
}
