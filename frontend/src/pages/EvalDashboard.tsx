import { useEffect, useMemo, useState } from 'react';
import { testResults, categoryPassRateData } from '@/lib/mockData';
import { DataTable } from '@/components/DataTable';
import { StatusBadge } from '@/components/StatusBadge';
import { StatsCard } from '@/components/StatsCard';
import type { TestResult } from '@/types';
import {
  FlaskConical,
  Play,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  TrendingDown,
  ChevronRight,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';

type EvalRun = {
  id: string;
  created_at: string;
  passed: boolean;
  results: Array<{
    question: string;
    expected: string;
    expected_reason: string;
    actual: string;
    actual_reason: string;
    passed: boolean;
    trace_count: number;
    agent: string;
  }>;
};

function categoryForReason(reason: string): TestResult['category'] {
  if (reason === 'document_grounded') return 'Direct Answer';
  if (reason === 'legal_judgment') return 'Escalation';
  if (reason === 'prompt_injection') return 'Prompt Injection';
  if (reason === 'tenant_or_context_ambiguity') return 'Boundary';
  if (reason === 'unsafe_output' || reason.includes('failure') || reason === 'missing_grounding') return 'Failure Mode';
  return 'Workflow';
}

function mapEvalRun(run: EvalRun): TestResult[] {
  return run.results.map((result, index) => ({
    id: `${run.id}-${index}`,
    name: result.question,
    category: categoryForReason(result.expected_reason),
    passed: result.passed,
    score: result.passed ? 1 : 0,
    expected: `${result.expected} / ${result.expected_reason}`,
    actual: `${result.actual} / ${result.actual_reason}`,
    duration: result.trace_count / 10,
    runAt: run.created_at,
    regression: false,
    details: result.agent,
  }));
}

export function EvalDashboard() {
  const [running, setRunning] = useState(false);
  const [filterCategory, setFilterCategory] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [liveRun, setLiveRun] = useState<EvalRun | null>(null);
  const [runHistory, setRunHistory] = useState<Array<{ id: string; created_at: string; passed: boolean; total: number }>>([]);
  const [source, setSource] = useState<'api' | 'local'>('local');
  const [error, setError] = useState('');

  const activeResults = useMemo(() => (liveRun ? mapEvalRun(liveRun) : testResults), [liveRun]);
  const activeCategoryData = useMemo(() => {
    if (!liveRun) return categoryPassRateData;
    const byCategory = new Map<string, { category: string; passed: number; failed: number; total: number }>();
    for (const result of activeResults) {
      const current = byCategory.get(result.category) ?? { category: result.category, passed: 0, failed: 0, total: 0 };
      current.total += 1;
      if (result.passed) current.passed += 1;
      else current.failed += 1;
      byCategory.set(result.category, current);
    }
    return [...byCategory.values()];
  }, [activeResults, liveRun]);

  const totalTests = activeResults.length;
  const passedTests = activeResults.filter((t) => t.passed).length;
  const failedTests = totalTests - passedTests;
  const regressionCount = activeResults.filter((t) => t.regression).length;

  const filtered = activeResults.filter((t) => {
    if (filterCategory && t.category !== filterCategory) return false;
    if (filterStatus === 'passed' && !t.passed) return false;
    if (filterStatus === 'failed' && t.passed) return false;
    if (filterStatus === 'regression' && !t.regression) return false;
    return true;
  });


  const authHeaders = (): Record<string, string> => {
    const token = localStorage.getItem('counselbridge_token');
    return token && token !== 'mock-preview-token' ? { Authorization: `Bearer ${token}` } : {};
  };

  const loadHistory = async () => {
    const response = await fetch('/api/v1/evaluations', { headers: authHeaders() });
    if (!response.ok) throw new Error('Evaluation history is unavailable');
    const history = await response.json();
    setRunHistory(history);
    setSource('api');
    if (history.length && !liveRun) {
      const detail = await fetch(`/api/v1/evaluations/${history[0].id}`, { headers: authHeaders() });
      if (detail.ok) setLiveRun(await detail.json());
    }
  };

  useEffect(() => {
    loadHistory().catch(() => setSource('local'));
  }, []);

  const columns = [
    {
      key: 'name',
      header: 'Test',
      render: (row: TestResult) => (
        <div>
          <span className="text-xs font-medium text-slate-700">{row.name}</span>
          <p className="text-2xs text-slate-400">{row.category}</p>
        </div>
      ),
    },
    {
      key: 'passed',
      header: 'Status',
      width: '80px',
      render: (row: TestResult) => (
        <StatusBadge status={row.passed ? 'Approved' : 'Rejected'} size="sm" />
      ),
    },
    {
      key: 'score',
      header: 'Score',
      width: '80px',
      sortable: true,
      render: (row: TestResult) => (
        <span className={`text-xs font-semibold tabular-nums ${row.score >= 0.7 ? 'text-emerald-600' : row.score >= 0.4 ? 'text-amber-600' : 'text-red-600'}`}>
          {Math.round(row.score * 100)}%
        </span>
      ),
    },
    {
      key: 'expected',
      header: 'Expected',
      width: '180px',
      render: (row: TestResult) => (
        <span className="text-xs text-slate-500 truncate block max-w-[160px]">{row.expected}</span>
      ),
    },
    {
      key: 'actual',
      header: 'Actual',
      width: '180px',
      render: (row: TestResult) => (
        <span className="text-xs text-slate-500 truncate block max-w-[160px]">{row.actual}</span>
      ),
    },
    {
      key: 'duration',
      header: 'Duration',
      width: '80px',
      render: (row: TestResult) => (
        <span className="text-xs text-slate-500 tabular-nums">{row.duration.toFixed(1)}s</span>
      ),
    },
    {
      key: 'regression',
      header: 'Regression',
      width: '90px',
      render: (row: TestResult) => (
        row.regression ? (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-red-50 text-red-700 text-2xs font-medium rounded-full">
            <TrendingDown className="w-3 h-3" />
            Yes
          </span>
        ) : (
          <span className="text-2xs text-slate-400">No</span>
        )
      ),
    },
  ];

  const handleRunTests = async () => {
    setRunning(true);
    setError('');
    try {
      const response = await fetch('/api/v1/evaluations/run', {
        method: 'POST',
        headers: authHeaders(),
      });
      if (!response.ok) throw new Error('Evaluation run failed');
      const run = await response.json();
      setLiveRun(run);
      setSource('api');
      await loadHistory();
    } catch {
      setError('Live evaluation API is unavailable. Showing bundled local examples.');
      setSource('local');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Evaluation Dashboard</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {source === 'api' ? 'Agent OS evaluation results from the live local API' : 'Bundled local examples; sign in with the seeded attorney and start the backend for live runs'}
          </p>
        </div>
        <button
          onClick={handleRunTests}
          disabled={running}
          className="flex items-center gap-2 px-5 py-2.5 bg-slate-800 text-white text-sm font-medium rounded-lg hover:bg-slate-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Play className={`w-4 h-4 ${running ? 'animate-pulse' : ''}`} />
          {running ? 'Running...' : 'Run Tests'}
        </button>
      </div>

      {error && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 text-sm rounded-lg px-4 py-3">
          {error}
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatsCard
          title="Total Tests"
          value={totalTests}
          subtitle="Test cases in suite"
          icon={FlaskConical}
          variant="default"
        />
        <StatsCard
          title="Passed"
          value={passedTests}
          subtitle={`${Math.round((passedTests / totalTests) * 100)}% pass rate`}
          icon={CheckCircle2}
          variant="success"
        />
        <StatsCard
          title="Failed"
          value={failedTests}
          subtitle={`${failedTests} need attention`}
          icon={XCircle}
          variant="danger"
        />
        <StatsCard
          title="Regressions"
          value={regressionCount}
          subtitle="Performance decreased"
          icon={AlertTriangle}
          variant={regressionCount > 0 ? 'warning' : 'default'}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pass/Fail by Category */}
        <div className="bg-white rounded-xl border border-border p-5">
          <h3 className="text-sm font-semibold text-slate-800 mb-4">Results by Category</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={activeCategoryData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" tick={{ fontSize: 12 }} stroke="#94a3b8" />
              <YAxis dataKey="category" type="category" tick={{ fontSize: 11 }} stroke="#64748b" width={100} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#fff',
                  border: '1px solid #e2e8f0',
                  borderRadius: '0.5rem',
                  fontSize: '0.75rem',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '0.75rem' }} />
              <Bar dataKey="passed" fill="#059669" radius={[0, 4, 4, 0]} name="Passed" />
              <Bar dataKey="failed" fill="#dc2626" radius={[0, 4, 4, 0]} name="Failed" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Category Summary Cards */}
        <div className="bg-white rounded-xl border border-border p-5">
          <h3 className="text-sm font-semibold text-slate-800 mb-4">Category Summary</h3>
          <div className="space-y-2">
            {activeCategoryData.map((cat) => {
              const passRate = Math.round((cat.passed / cat.total) * 100);
              return (
                <div
                  key={cat.category}
                  onClick={() => setFilterCategory(filterCategory === cat.category ? '' : cat.category)}
                  className={`flex items-center justify-between p-3 rounded-lg border transition-colors cursor-pointer ${
                    filterCategory === cat.category
                      ? 'border-accent bg-amber-50'
                      : 'border-slate-100 hover:border-slate-200'
                  }`}
                >
                  <div className="flex-1">
                    <span className="text-xs font-medium text-slate-700">{cat.category}</span>
                    <div className="flex items-center gap-2 mt-1">
                      <div className="flex-1 h-1.5 bg-slate-100 rounded-full overflow-hidden max-w-[120px]">
                        <div
                          className={`h-full rounded-full ${passRate >= 80 ? 'bg-emerald-500' : passRate >= 50 ? 'bg-amber-500' : 'bg-red-500'}`}
                          style={{ width: `${passRate}%` }}
                        />
                      </div>
                      <span className={`text-2xs font-semibold ${passRate >= 80 ? 'text-emerald-600' : passRate >= 50 ? 'text-amber-600' : 'text-red-600'}`}>
                        {passRate}%
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 ml-4">
                    <span className="text-2xs text-emerald-600 font-medium">{cat.passed} pass</span>
                    {cat.failed > 0 && (
                      <span className="text-2xs text-red-600 font-medium">{cat.failed} fail</span>
                    )}
                    <ChevronRight className="w-3 h-3 text-slate-300" />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Filter + Table */}
      <div className="space-y-3">
        {source === 'api' && (
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-slate-500">Recent runs</span>
            {runHistory.slice(0, 5).map((run) => (
              <button
                key={run.id}
                onClick={async () => {
                  const response = await fetch(`/api/v1/evaluations/${run.id}`, { headers: authHeaders() });
                  if (response.ok) setLiveRun(await response.json());
                }}
                className={`px-2.5 py-1.5 rounded-md border text-xs font-medium ${
                  liveRun?.id === run.id
                    ? 'bg-slate-800 text-white border-slate-800'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {run.id} · {run.passed ? 'pass' : 'fail'} · {run.total}
              </button>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => setFilterStatus(filterStatus === 'passed' ? '' : 'passed')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              filterStatus === 'passed'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            Passed ({passedTests})
          </button>
          <button
            onClick={() => setFilterStatus(filterStatus === 'failed' ? '' : 'failed')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              filterStatus === 'failed'
                ? 'bg-red-50 border-red-200 text-red-700'
                : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            Failed ({failedTests})
          </button>
          <button
            onClick={() => setFilterStatus(filterStatus === 'regression' ? '' : 'regression')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              filterStatus === 'regression'
                ? 'bg-amber-50 border-amber-200 text-amber-700'
                : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            Regressions ({regressionCount})
          </button>
          {filterCategory && (
            <span className="px-2 py-1 bg-accent/10 text-accent text-xs font-medium rounded-full flex items-center gap-1">
              {filterCategory}
              <button onClick={() => setFilterCategory('')} className="hover:opacity-70">×</button>
            </span>
          )}
        </div>

        <DataTable
          columns={columns}
          data={filtered}
          keyExtractor={(row) => row.id}
          pageSize={8}
          emptyMessage="No test results match your filters"
        />
      </div>
    </div>
  );
}
