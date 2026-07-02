import { useState } from 'react';
import { clients, matters } from '@/lib/mockData';
import { DataTable } from '@/components/DataTable';
import { StatusBadge } from '@/components/StatusBadge';
import type { Client } from '@/types';
import {
  Plus,
  Search,
  Building2,
  Mail,
  Phone,
  UserCircle,
  FolderOpen,
  X,
  Users,
} from 'lucide-react';

export function Clients() {
  const [search, setSearch] = useState('');
  const [selectedClient, setSelectedClient] = useState<Client | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);

  const filtered = clients.filter(
    (c) =>
      c.name.toLowerCase().includes(search.toLowerCase()) ||
      c.industry.toLowerCase().includes(search.toLowerCase())
  );

  const clientMatters = (clientId: string) => matters.filter((m) => m.clientId === clientId);

  const columns = [
    {
      key: 'name',
      header: 'Client',
      render: (row: Client) => (
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0">
            <Building2 className="w-4 h-4 text-slate-500" />
          </div>
          <div>
            <span className="text-xs font-medium text-slate-800">{row.name}</span>
            <p className="text-2xs text-slate-400">{row.industry}</p>
          </div>
        </div>
      ),
    },
    { key: 'tier', header: 'Tier', render: (row: Client) => <StatusBadge status={row.tier} size="sm" /> },
    { key: 'status', header: 'Status', render: (row: Client) => <StatusBadge status={row.status} size="sm" /> },
    {
      key: 'contactEmail',
      header: 'Contact',
      render: (row: Client) => (
        <div>
          <span className="text-xs text-slate-600">{row.contactEmail}</span>
          <p className="text-2xs text-slate-400">{row.contactPhone}</p>
        </div>
      ),
    },
    {
      key: 'accountManager',
      header: 'Account Manager',
      render: (row: Client) => (
        <div className="flex items-center gap-1.5">
          <UserCircle className="w-3.5 h-3.5 text-slate-400" />
          <span className="text-xs text-slate-600">{row.accountManager}</span>
        </div>
      ),
    },
    {
      key: 'matters',
      header: 'Matters',
      render: (row: Client) => (
        <span className="text-xs text-slate-600">{clientMatters(row.id).length} open</span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Clients</h1>
          <p className="text-sm text-slate-500 mt-0.5">{clients.length} clients · {matters.length} matters</p>
        </div>
        <button
          onClick={() => setShowAddModal(true)}
          className="flex items-center gap-1.5 px-4 py-2 bg-slate-800 text-white text-xs font-medium rounded-lg hover:bg-slate-700 transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Add Client
        </button>
      </div>

      {/* Search */}
      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
        <input
          type="text"
          placeholder="Search clients..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 focus:border-accent"
        />
      </div>

      {/* Table */}
      <DataTable
        columns={columns}
        data={filtered}
        keyExtractor={(row) => row.id}
        onRowClick={(row) => setSelectedClient(row)}
        pageSize={6}
        emptyMessage="No clients found"
      />

      {/* Client Detail Modal */}
      {selectedClient && (
        <>
          <div className="fixed inset-0 bg-black/30 z-40" onClick={() => setSelectedClient(null)} />
          <div className="fixed inset-y-0 right-0 w-[480px] bg-white shadow-xl z-50 overflow-y-auto">
            <div className="flex items-center justify-between p-4 border-b border-border">
              <h2 className="text-lg font-semibold text-slate-800">Client Details</h2>
              <button onClick={() => setSelectedClient(null)} className="p-1.5 hover:bg-slate-100 rounded-lg">
                <X className="w-4 h-4 text-slate-500" />
              </button>
            </div>
            <div className="p-5 space-y-5">
              {/* Info */}
              <div className="flex items-start gap-4">
                <div className="w-12 h-12 rounded-xl bg-slate-100 flex items-center justify-center flex-shrink-0">
                  <Building2 className="w-6 h-6 text-slate-500" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-slate-800">{selectedClient.name}</h3>
                  <div className="flex items-center gap-2 mt-1">
                    <StatusBadge status={selectedClient.tier} size="sm" />
                    <StatusBadge status={selectedClient.status} size="sm" />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Industry</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedClient.industry}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Account Manager</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedClient.accountManager}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Mail className="w-3.5 h-3.5 text-slate-400" />
                  <span className="text-xs text-slate-600">{selectedClient.contactEmail}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <Phone className="w-3.5 h-3.5 text-slate-400" />
                  <span className="text-xs text-slate-600">{selectedClient.contactPhone}</span>
                </div>
              </div>

              <div>
                <span className="text-2xs font-semibold text-slate-500 uppercase">Notes</span>
                <p className="text-xs text-slate-600 mt-1 bg-slate-50 p-3 rounded-lg">{selectedClient.notes}</p>
              </div>

              {/* Matters */}
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h4 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                    <FolderOpen className="w-4 h-4 text-slate-500" />
                    Matters ({clientMatters(selectedClient.id).length})
                  </h4>
                  <button className="flex items-center gap-1 px-2.5 py-1 text-2xs font-medium bg-slate-100 text-slate-600 rounded hover:bg-slate-200 transition-colors">
                    <Plus className="w-3 h-3" />
                    Add
                  </button>
                </div>
                <div className="space-y-2">
                  {clientMatters(selectedClient.id).map((matter) => (
                    <div
                      key={matter.id}
                      className="p-3 rounded-lg border border-slate-100 hover:border-slate-200 transition-colors"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-medium text-slate-700">{matter.name}</span>
                        <StatusBadge status={matter.status} size="sm" />
                      </div>
                      <div className="flex items-center gap-3 mt-1.5">
                        <span className="text-2xs text-slate-400">{matter.type}</span>
                        <span className="text-2xs text-slate-300">·</span>
                        <span className="text-2xs text-slate-400">Lead: {matter.leadAttorney}</span>
                        <span className="text-2xs text-slate-300">·</span>
                        <span className="text-2xs text-slate-400 flex items-center gap-1">
                          <Users className="w-2.5 h-2.5" />
                          {matter.users.length}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </>
      )}

      {/* Add Client Modal (placeholder) */}
      {showAddModal && (
        <>
          <div className="fixed inset-0 bg-black/30 z-40" onClick={() => setShowAddModal(false)} />
          <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6">
              <h2 className="text-lg font-semibold text-slate-800 mb-4">Add New Client</h2>
              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Client Name</label>
                  <input className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Industry</label>
                  <select className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white">
                    <option>Technology</option>
                    <option>Healthcare</option>
                    <option>Financial Services</option>
                    <option>Real Estate</option>
                    <option>Other</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Contact Email</label>
                  <input type="email" className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30" />
                </div>
              </div>
              <div className="flex justify-end gap-2 mt-5">
                <button onClick={() => setShowAddModal(false)} className="px-4 py-2 text-xs text-slate-600 hover:bg-slate-50 rounded-lg transition-colors">
                  Cancel
                </button>
                <button onClick={() => setShowAddModal(false)} className="px-4 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
                  Create Client
                </button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
