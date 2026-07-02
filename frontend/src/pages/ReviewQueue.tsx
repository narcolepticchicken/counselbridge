import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { DataTable } from '@/components/DataTable';
import { StatusBadge } from '@/components/StatusBadge';
import { SLATimer } from '@/components/SLATimer';
import { ConfidenceBadge } from '@/components/ConfidenceBadge';
import { reviewItems, clients, users, matters } from '@/lib/mockData';
import { useReviewStore } from '@/lib/store';
import type { ReviewItem } from '@/types';
import {
  Filter,
  RotateCcw,
  Eye,
  CheckCircle2,
  XCircle,
  MessageSquareQuote,
} from 'lucide-react';

export function ReviewQueue() {
  const navigate = useNavigate();
  const { filters, setFilters, resetFilters } = useReviewStore();
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [showFilters, setShowFilters] = useState(true);

  const filteredItems = reviewItems.filter((item) => {
    if (filters.status && item.status !== filters.status) return false;
    if (filters.priority && item.priority !== filters.priority) return false;
    if (filters.client && item.clientId !== filters.client) return false;
    if (filters.assignedTo && item.assignedTo !== filters.assignedTo) return false;
    if (filters.search) {
      const q = filters.search.toLowerCase();
      return (
        item.question.toLowerCase().includes(q) ||
        item.id.toLowerCase().includes(q) ||
        item.classification.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const getClientName = (id: string) => clients.find((c) => c.id === id)?.name ?? id;
  const getMatterName = (id: string) => matters.find((m) => m.id === id)?.name ?? id;
  const getUserName = (id: string) => users.find((u) => u.id === id)?.name ?? id;

  const columns = [
    {
      key: 'id',
      header: 'ID',
      width: '80px',
      render: (row: ReviewItem) => (
        <span className="text-xs font-mono font-medium text-slate-700">{row.id.toUpperCase()}</span>
      ),
    },
    {
      key: 'clientId',
      header: 'Client',
      width: '180px',
      render: (row: ReviewItem) => (
        <div>
          <span className="text-xs font-medium text-slate-700">{getClientName(row.clientId)}</span>
          <p className="text-2xs text-slate-400 mt-0.5 truncate">{getMatterName(row.matterId)}</p>
        </div>
      ),
    },
    {
      key: 'question',
      header: 'Question',
      render: (row: ReviewItem) => (
        <div>
          <p className="text-xs text-slate-700 line-clamp-2 max-w-md">{row.question}</p>
          <span className="text-2xs text-slate-400 mt-0.5 inline-block">{row.classification}</span>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      width: '120px',
      sortable: true,
      render: (row: ReviewItem) => <StatusBadge status={row.status} size="sm" />,
    },
    {
      key: 'priority',
      header: 'Priority',
      width: '100px',
      sortable: true,
      render: (row: ReviewItem) => <StatusBadge status={row.priority} size="sm" />,
    },
    {
      key: 'slaDeadline',
      header: 'SLA',
      width: '110px',
      render: (row: ReviewItem) => <SLATimer deadline={row.slaDeadline} size="sm" showIcon={false} />,
    },
    {
      key: 'confidence',
      header: 'Confidence',
      width: '100px',
      render: (row: ReviewItem) => <ConfidenceBadge confidence={row.confidence} size="sm" showIcon={false} />,
    },
    {
      key: 'assignedTo',
      header: 'Assigned',
      width: '120px',
      render: (row: ReviewItem) => (
        <span className="text-xs text-slate-600">{getUserName(row.assignedTo)}</span>
      ),
    },
    {
      key: 'actions',
      header: '',
      width: '60px',
      render: (row: ReviewItem) => (
        <div className="flex items-center gap-1">
          <button
            onClick={(e) => {
              e.stopPropagation();
              navigate(`/review/${row.id}`);
            }}
            className="p-1 hover:bg-slate-100 rounded transition-colors"
            title="View details"
          >
            <Eye className="w-3.5 h-3.5 text-slate-400" />
          </button>
        </div>
      ),
    },
  ];

  const statusCounts = {
    Pending: reviewItems.filter((r) => r.status === 'Pending').length,
    'In Review': reviewItems.filter((r) => r.status === 'In Review').length,
    Approved: reviewItems.filter((r) => r.status === 'Approved').length,
    Rejected: reviewItems.filter((r) => r.status === 'Rejected').length,
    'Needs Info': reviewItems.filter((r) => r.status === 'Needs Info').length,
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Review Queue</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {reviewItems.length} total reviews · {reviewItems.filter((r) => r.status === 'Pending' || r.status === 'In Review').length} active
          </p>
        </div>
        <div className="flex items-center gap-2">
          {selectedIds.size > 0 && (
            <div className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 text-white text-xs font-medium rounded-lg">
              <CheckCircle2 className="w-3.5 h-3.5" />
              {selectedIds.size} selected
            </div>
          )}
          <button
            onClick={() => setShowFilters(!showFilters)}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
          >
            <Filter className="w-3.5 h-3.5" />
            Filters
          </button>
        </div>
      </div>

      {/* Status summary */}
      <div className="flex flex-wrap gap-2">
        {Object.entries(statusCounts).map(([status, count]) => (
          <button
            key={status}
            onClick={() => setFilters({ status: filters.status === status ? '' : status })}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              filters.status === status
                ? 'bg-slate-800 text-white border-slate-800'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            <StatusBadge status={status} size="sm" />
            <span className={filters.status === status ? 'text-white' : ''}>{count}</span>
          </button>
        ))}
      </div>

      {/* Filter Bar */}
      {showFilters && (
        <div className="bg-white rounded-lg border border-border p-4 space-y-3">
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex-1 min-w-[200px]">
              <input
                type="text"
                placeholder="Search reviews..."
                value={filters.search}
                onChange={(e) => setFilters({ search: e.target.value })}
                className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 focus:border-accent"
              />
            </div>
            <select
              value={filters.priority}
              onChange={(e) => setFilters({ priority: e.target.value })}
              className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
            >
              <option value="">All Priorities</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
            <select
              value={filters.client}
              onChange={(e) => setFilters({ client: e.target.value })}
              className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
            >
              <option value="">All Clients</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            <select
              value={filters.assignedTo}
              onChange={(e) => setFilters({ assignedTo: e.target.value })}
              className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
            >
              <option value="">All Assignees</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>{u.name}</option>
              ))}
            </select>
            <button
              onClick={resetFilters}
              className="flex items-center gap-1 px-3 py-2 text-xs text-slate-500 hover:text-slate-700 transition-colors"
            >
              <RotateCcw className="w-3 h-3" />
              Reset
            </button>
          </div>
        </div>
      )}

      {/* Bulk Actions */}
      {selectedIds.size > 0 && (
        <div className="flex items-center gap-2 px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-lg">
          <span className="text-xs font-medium text-slate-600">{selectedIds.size} selected:</span>
          <button className="flex items-center gap-1 px-2.5 py-1 text-2xs font-medium bg-emerald-50 text-emerald-700 rounded hover:bg-emerald-100 transition-colors">
            <CheckCircle2 className="w-3 h-3" />
            Approve
          </button>
          <button className="flex items-center gap-1 px-2.5 py-1 text-2xs font-medium bg-red-50 text-red-700 rounded hover:bg-red-100 transition-colors">
            <XCircle className="w-3 h-3" />
            Reject
          </button>
          <button className="flex items-center gap-1 px-2.5 py-1 text-2xs font-medium bg-amber-50 text-amber-700 rounded hover:bg-amber-100 transition-colors">
            <MessageSquareQuote className="w-3 h-3" />
            Request Info
          </button>
        </div>
      )}

      {/* Table */}
      <DataTable
        columns={columns}
        data={filteredItems}
        keyExtractor={(row) => row.id}
        onRowClick={(row) => navigate(`/review/${row.id}`)}
        selectable
        selectedIds={selectedIds}
        onSelectionChange={setSelectedIds}
        pageSize={8}
        emptyMessage="No reviews match your filters"
      />
    </div>
  );
}
