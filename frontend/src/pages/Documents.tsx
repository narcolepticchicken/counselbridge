import { useState } from 'react';
import { documents, clients } from '@/lib/mockData';
import { DataTable } from '@/components/DataTable';
import { StatusBadge } from '@/components/StatusBadge';
import type { Document } from '@/types';
import {
  Upload,
  Search,
  FileText,
  X,
  Download,
  Clock,
  FileUp,
} from 'lucide-react';

export function Documents() {
  const [search, setSearch] = useState('');
  const [filterType, setFilterType] = useState('');
  const [filterClient, setFilterClient] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [selectedDoc, setSelectedDoc] = useState<Document | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const filtered = documents.filter((d) => {
    if (search && !d.name.toLowerCase().includes(search.toLowerCase())) return false;
    if (filterType && d.type !== filterType) return false;
    if (filterClient && d.clientId !== filterClient) return false;
    if (filterStatus && d.status !== filterStatus) return false;
    return true;
  });

  const getClientName = (id: string) => clients.find((c) => c.id === id)?.name ?? id;

  const columns = [
    {
      key: 'name',
      header: 'Document',
      render: (row: Document) => (
        <div className="flex items-center gap-2.5">
          <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 ${
            row.type === 'Case Law' ? 'bg-blue-50' :
            row.type === 'Statute' ? 'bg-emerald-50' :
            row.type === 'Regulation' ? 'bg-amber-50' :
            'bg-slate-50'
          }`}>
            <FileText className={`w-4 h-4 ${
              row.type === 'Case Law' ? 'text-blue-500' :
              row.type === 'Statute' ? 'text-emerald-500' :
              row.type === 'Regulation' ? 'text-amber-500' :
              'text-slate-500'
            }`} />
          </div>
          <div>
            <span className="text-xs font-medium text-slate-800">{row.name}</span>
            <p className="text-2xs text-slate-400">{row.size} · v{row.version}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      width: '100px',
      render: (row: Document) => <span className="text-xs text-slate-600">{row.type}</span>,
    },
    {
      key: 'authority',
      header: 'Authority',
      width: '100px',
      render: (row: Document) => <StatusBadge status={row.authority} size="sm" />,
    },
    {
      key: 'clientId',
      header: 'Client',
      width: '160px',
      render: (row: Document) => <span className="text-xs text-slate-600">{getClientName(row.clientId)}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      width: '100px',
      render: (row: Document) => <StatusBadge status={row.status} size="sm" />,
    },
    {
      key: 'uploadedAt',
      header: 'Uploaded',
      width: '100px',
      render: (row: Document) => <span className="text-xs text-slate-500">{row.uploadedAt}</span>,
    },
  ];

  const docTypes = [...new Set(documents.map((d) => d.type))];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Documents</h1>
          <p className="text-sm text-slate-500 mt-0.5">{documents.length} documents in knowledge base</p>
        </div>
        <label className="flex items-center gap-1.5 px-4 py-2 bg-slate-800 text-white text-xs font-medium rounded-lg hover:bg-slate-700 transition-colors cursor-pointer">
          <Upload className="w-3.5 h-3.5" />
          Upload
          <input type="file" className="hidden" onChange={() => {}} />
        </label>
      </div>

      {/* Upload Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); }}
        className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors ${
          dragOver ? 'border-accent bg-amber-50' : 'border-slate-200 bg-white hover:border-slate-300'
        }`}
      >
        <FileUp className="w-8 h-8 text-slate-300 mx-auto mb-2" />
        <p className="text-sm text-slate-600 font-medium">Drag and drop files here</p>
        <p className="text-xs text-slate-400 mt-0.5">or click the Upload button above</p>
        <p className="text-2xs text-slate-400 mt-1">Supports PDF, DOCX, TXT (max 50MB)</p>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-lg border border-border p-3">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search documents..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30"
            />
          </div>
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Types</option>
            {docTypes.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <select
            value={filterClient}
            onChange={(e) => setFilterClient(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 bg-white"
          >
            <option value="">All Statuses</option>
            <option value="Active">Active</option>
            <option value="Processing">Processing</option>
            <option value="Archived">Archived</option>
            <option value="Error">Error</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <DataTable
        columns={columns}
        data={filtered}
        keyExtractor={(row) => row.id}
        onRowClick={(row) => setSelectedDoc(row)}
        pageSize={8}
        emptyMessage="No documents found"
      />

      {/* Detail Modal */}
      {selectedDoc && (
        <>
          <div className="fixed inset-0 bg-black/30 z-40" onClick={() => setSelectedDoc(null)} />
          <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6">
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-blue-50 flex items-center justify-center">
                    <FileText className="w-5 h-5 text-blue-500" />
                  </div>
                  <div>
                    <h2 className="text-base font-semibold text-slate-800">{selectedDoc.name}</h2>
                    <div className="flex items-center gap-2 mt-0.5">
                      <StatusBadge status={selectedDoc.status} size="sm" />
                      <StatusBadge status={selectedDoc.authority} size="sm" />
                    </div>
                  </div>
                </div>
                <button onClick={() => setSelectedDoc(null)} className="p-1.5 hover:bg-slate-100 rounded-lg">
                  <X className="w-4 h-4 text-slate-500" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-4 mt-5 text-sm">
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Type</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedDoc.type}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Client</span>
                  <p className="text-xs text-slate-700 mt-0.5">{getClientName(selectedDoc.clientId)}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Size</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedDoc.size}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Version</span>
                  <p className="text-xs text-slate-700 mt-0.5">v{selectedDoc.version}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Uploaded</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedDoc.uploadedAt}</p>
                </div>
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase">By</span>
                  <p className="text-xs text-slate-700 mt-0.5">{selectedDoc.uploadedBy}</p>
                </div>
              </div>

              {selectedDoc.tags.length > 0 && (
                <div className="mt-4">
                  <span className="text-2xs font-semibold text-slate-500 uppercase">Tags</span>
                  <div className="flex flex-wrap gap-1.5 mt-1.5">
                    {selectedDoc.tags.map((tag) => (
                      <span key={tag} className="px-2 py-0.5 bg-slate-100 text-slate-600 text-2xs font-medium rounded-full">
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Version history */}
              <div className="mt-5">
                <h4 className="text-xs font-semibold text-slate-700 mb-2">Version History</h4>
                <div className="space-y-1.5">
                  {Array.from({ length: selectedDoc.version }, (_, i) => i + 1).reverse().map((v) => (
                    <div key={v} className="flex items-center justify-between px-3 py-2 bg-slate-50 rounded-lg">
                      <div className="flex items-center gap-2">
                        <Clock className="w-3 h-3 text-slate-400" />
                        <span className="text-xs text-slate-600">Version {v}</span>
                      </div>
                      <button className="text-2xs text-accent hover:underline">View</button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="flex justify-end gap-2 mt-5">
                <button className="flex items-center gap-1.5 px-4 py-2 text-xs text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200 transition-colors">
                  <Download className="w-3.5 h-3.5" />
                  Download
                </button>
                <button onClick={() => setSelectedDoc(null)} className="px-4 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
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
