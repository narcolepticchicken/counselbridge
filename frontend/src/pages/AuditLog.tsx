import { useState } from 'react';
import { auditEvents } from '@/lib/mockData';
import { DataTable } from '@/components/DataTable';
import { StatusBadge } from '@/components/StatusBadge';
import type { AuditEvent } from '@/types';
import {
  Download,
  Search,
  RotateCcw,
  Radio,
  X,
  FileJson,
} from 'lucide-react';
import { format } from 'date-fns';

export function AuditLog() {
  const [search, setSearch] = useState('');
  const [filterAction, setFilterAction] = useState('');
  const [filterEntity, setFilterEntity] = useState('');
  const [filterResult, setFilterResult] = useState('');
  const [selectedEvent, setSelectedEvent] = useState<AuditEvent | null>(null);

  const filtered = auditEvents.filter((e) => {
    if (search && !e.actor.toLowerCase().includes(search.toLowerCase()) && !e.action.includes(search)) return false;
    if (filterAction && !e.action.includes(filterAction)) return false;
    if (filterEntity && e.entity !== filterEntity) return false;
    if (filterResult && e.result !== filterResult) return false;
    return true;
  });

  const actions = [...new Set(auditEvents.map((e) => e.action.split('.')[0]))];
  const entities = [...new Set(auditEvents.map((e) => e.entity))];

  const columns = [
    {
      key: 'timestamp',
      header: 'Timestamp',
      width: '150px',
      sortable: true,
      render: (row: AuditEvent) => (
        <span className="text-xs text-slate-600 font-mono">
          {format(new Date(row.timestamp), 'MMM d, HH:mm')}
        </span>
      ),
    },
    {
      key: 'actor',
      header: 'Actor',
      width: '130px',
      sortable: true,
      render: (row: AuditEvent) => (
        <span className="text-xs font-medium text-slate-700">{row.actor}</span>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      width: '160px',
      render: (row: AuditEvent) => (
        <span className="text-xs text-slate-600">{row.action}</span>
      ),
    },
    {
      key: 'entity',
      header: 'Entity',
      width: '100px',
      render: (row: AuditEvent) => <span className="text-xs text-slate-600">{row.entity}</span>,
    },
    {
      key: 'entityId',
      header: 'Entity ID',
      width: '90px',
      render: (row: AuditEvent) => (
        <span className="text-xs font-mono text-slate-500">{row.entityId.toUpperCase()}</span>
      ),
    },
    {
      key: 'result',
      header: 'Result',
      width: '90px',
      render: (row: AuditEvent) => <StatusBadge status={row.result} size="sm" />,
    },
    {
      key: 'ipAddress',
      header: 'IP',
      width: '100px',
      render: (row: AuditEvent) => (
        <span className="text-xs font-mono text-slate-400">{row.ipAddress}</span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Audit Log</h1>
          <p className="text-sm text-slate-500 mt-0.5">{filtered.length} events · Real-time tracking</p>
        </div>
        <div className="flex items-center gap-2">
          {/* Real-time indicator */}
          <div className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 rounded-lg">
            <Radio className="w-3 h-3 text-emerald-500 animate-pulse" />
            <span className="text-2xs font-medium text-emerald-700">Live</span>
          </div>
          <button className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors">
            <Download className="w-3.5 h-3.5" />
            Export
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-lg border border-border p-3">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by actor or action..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30"
            />
          </div>
          <select
            value={filterAction}
            onChange={(e) => setFilterAction(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Actions</option>
            {actions.map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>
          <select
            value={filterEntity}
            onChange={(e) => setFilterEntity(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Entities</option>
            {entities.map((e) => (
              <option key={e} value={e}>{e}</option>
            ))}
          </select>
          <select
            value={filterResult}
            onChange={(e) => setFilterResult(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Results</option>
            <option value="Success">Success</option>
            <option value="Failure">Failure</option>
            <option value="Warning">Warning</option>
          </select>
          <button
            onClick={() => { setSearch(''); setFilterAction(''); setFilterEntity(''); setFilterResult(''); }}
            className="flex items-center gap-1 px-3 py-2 text-xs text-slate-500 hover:text-slate-700 transition-colors"
          >
            <RotateCcw className="w-3 h-3" />
            Reset
          </button>
        </div>
      </div>

      {/* Table */}
      <DataTable
        columns={columns}
        data={filtered}
        keyExtractor={(row) => row.id}
        onRowClick={(row) => setSelectedEvent(row)}
        pageSize={10}
        emptyMessage="No audit events match your filters"
      />

      {/* Event Detail Modal */}
      {selectedEvent && (
        <>
          <div className="fixed inset-0 bg-black/30 z-40" onClick={() => setSelectedEvent(null)} />
          <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-xl shadow-xl max-w-xl w-full p-6">
              <div className="flex items-start justify-between mb-5">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center">
                    <FileJson className="w-5 h-5 text-slate-500" />
                  </div>
                  <div>
                    <h2 className="text-base font-semibold text-slate-800">Event Details</h2>
                    <span className="text-2xs text-slate-400 font-mono">{selectedEvent.id}</span>
                  </div>
                </div>
                <button onClick={() => setSelectedEvent(null)} className="p-1.5 hover:bg-slate-100 rounded-lg">
                  <X className="w-4 h-4 text-slate-500" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 mb-4">
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Timestamp</span>
                  <p className="text-xs text-slate-700 mt-0.5 font-mono">
                    {format(new Date(selectedEvent.timestamp), 'yyyy-MM-dd HH:mm:ss')}
                  </p>
                </div>
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Actor</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedEvent.actor}</p>
                </div>
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Action</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedEvent.action}</p>
                </div>
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Result</span>
                  <div className="mt-0.5"><StatusBadge status={selectedEvent.result} size="sm" /></div>
                </div>
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Entity</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedEvent.entity} · {selectedEvent.entityId}</p>
                </div>
                <div className="bg-slate-50 rounded-lg p-3">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">IP Address</span>
                  <p className="text-xs text-slate-700 mt-0.5 font-mono">{selectedEvent.ipAddress}</p>
                </div>
              </div>

              <div>
                <span className="text-2xs font-semibold text-slate-500 uppercase">Details (JSON)</span>
                <pre className="mt-1.5 p-3 bg-slate-800 text-slate-200 rounded-lg text-xs overflow-x-auto font-mono leading-relaxed">
                  {JSON.stringify(selectedEvent.details, null, 2)}
                </pre>
              </div>

              <div className="flex justify-end mt-4">
                <button onClick={() => setSelectedEvent(null)} className="px-4 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
                  Close
                </button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
