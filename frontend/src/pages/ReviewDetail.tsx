import { useParams, useNavigate } from 'react-router-dom';
import { reviewItems, clients, matters, users } from '@/lib/mockData';
import { StatusBadge } from '@/components/StatusBadge';
import { ConfidenceBadge } from '@/components/ConfidenceBadge';
import { SLATimer } from '@/components/SLATimer';
import { CitationCard } from '@/components/CitationCard';
import {
  ArrowLeft,
  Send,
  CheckCircle2,
  XCircle,
  MessageSquareQuote,
  FileText,
  User,
  AlertTriangle,
  Bot,
  Pencil,
  StickyNote,
  History,
} from 'lucide-react';
import { useState } from 'react';
import { format } from 'date-fns';

export function ReviewDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'draft' | 'edit'>('draft');
  const [editorContent, setEditorContent] = useState('');
  const [internalNotes, setInternalNotes] = useState('');

  const review = reviewItems.find((r) => r.id === id);

  if (!review) {
    return (
      <div className="flex flex-col items-center justify-center py-20">
        <AlertTriangle className="w-12 h-12 text-slate-300 mb-4" />
        <h2 className="text-lg font-semibold text-slate-700">Review not found</h2>
        <p className="text-sm text-slate-500 mt-1">The review you are looking for does not exist.</p>
        <button
          onClick={() => navigate('/review-queue')}
          className="mt-4 px-4 py-2 text-sm text-accent hover:underline"
        >
          Back to queue
        </button>
      </div>
    );
  }

  const client = clients.find((c) => c.id === review.clientId);
  const matter = matters.find((m) => m.id === review.matterId);
  const assignee = users.find((u) => u.id === review.assignedTo);

  const actionButtons = [
    {
      label: 'Approve & Send',
      icon: Send,
      variant: 'bg-emerald-600 hover:bg-emerald-700 text-white',
      desc: 'Send response to client',
    },
    {
      label: 'Approve with Edits',
      icon: CheckCircle2,
      variant: 'bg-slate-800 hover:bg-slate-700 text-white',
      desc: 'Save edits and send',
    },
    {
      label: 'Reject',
      icon: XCircle,
      variant: 'bg-red-600 hover:bg-red-700 text-white',
      desc: 'Return for revision',
    },
    {
      label: 'Request Info',
      icon: MessageSquareQuote,
      variant: 'bg-amber-600 hover:bg-amber-700 text-white',
      desc: 'Ask for more details',
    },
  ];

  const formatAiDraft = (text: string) => {
    return text.split('\n').map((line, i) => {
      if (line.startsWith('**') && line.endsWith('**')) {
        return (
          <p key={i} className="text-sm font-semibold text-slate-800 mt-3 mb-1">
            {line.replace(/\*\*/g, '')}
          </p>
        );
      }
      if (line.startsWith('* **')) {
        return (
          <li key={i} className="text-sm text-slate-700 ml-4 mb-1">
            <span className="font-medium">{line.replace(/\* \*\*/g, '').replace(/\*\*/g, '')}</span>
          </li>
        );
      }
      if (line.match(/^\d+\./)) {
        return (
          <li key={i} className="text-sm text-slate-700 ml-4 mb-1">
            {line.replace(/^\d+\.\s*\*\*/, '').replace(/\*\*/g, '')}
          </li>
        );
      }
      if (line.trim() === '') return null;
      return (
        <p key={i} className="text-sm text-slate-700 mb-1.5 leading-relaxed">
          {line.replace(/\*\*/g, '')}
        </p>
      );
    });
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/review-queue')}
            className="p-2 text-slate-500 hover:bg-slate-100 rounded-lg transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold text-slate-800">{review.id.toUpperCase()}</h1>
              <StatusBadge status={review.status} size="sm" />
              <StatusBadge status={review.priority} size="sm" />
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {client?.name} · {matter?.name}
            </p>
          </div>
        </div>
        <SLATimer deadline={review.slaDeadline} size="lg" />
      </div>

      {/* 3-Panel Layout */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* LEFT: Source Packet */}
        <div className="xl:col-span-3 space-y-4">
          <div className="bg-white rounded-xl border border-border overflow-hidden">
            <div className="px-4 py-3 border-b border-border bg-slate-50/50 flex items-center gap-2">
              <FileText className="w-4 h-4 text-slate-500" />
              <h3 className="text-sm font-semibold text-slate-800">Source Packet</h3>
              <span className="ml-auto text-2xs text-slate-500">{review.citations.length} sources</span>
            </div>
            <div className="p-3 space-y-2 max-h-[calc(100vh-300px)] overflow-y-auto">
              {review.citations.length === 0 ? (
                <div className="text-center py-6 text-xs text-slate-400">
                  <FileText className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                  No sources retrieved
                </div>
              ) : (
                review.citations.map((citation) => (
                  <CitationCard key={citation.id} citation={citation} compact />
                ))
              )}
            </div>
          </div>

          {/* Escalation reason */}
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
            <div className="flex items-center gap-2 mb-2">
              <AlertTriangle className="w-4 h-4 text-amber-600" />
              <h4 className="text-xs font-semibold text-amber-800 uppercase tracking-wide">Escalation Reason</h4>
            </div>
            <p className="text-xs text-amber-700 leading-relaxed">{review.escalationReason}</p>
          </div>
        </div>

        {/* CENTER: AI Draft & Editor */}
        <div className="xl:col-span-6 space-y-4">
          {/* Original Question */}
          <div className="bg-white rounded-xl border border-border p-4">
            <div className="flex items-center gap-2 mb-2">
              <MessageSquareQuote className="w-4 h-4 text-slate-500" />
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">Original Question</span>
            </div>
            <p className="text-sm text-slate-800 font-medium leading-relaxed">{review.question}</p>
            <div className="flex items-center gap-2 mt-2">
              <ConfidenceBadge confidence={review.confidence} size="sm" />
              <span className="text-2xs text-slate-400">·</span>
              <span className="text-2xs text-slate-500">{review.classification}</span>
            </div>
          </div>

          {/* AI Draft / Editor Tabs */}
          <div className="bg-white rounded-xl border border-border overflow-hidden">
            <div className="flex border-b border-border">
              <button
                onClick={() => setActiveTab('draft')}
                className={`flex items-center gap-2 px-4 py-2.5 text-xs font-medium transition-colors border-b-2 ${
                  activeTab === 'draft'
                    ? 'border-slate-800 text-slate-800'
                    : 'border-transparent text-slate-500 hover:text-slate-700'
                }`}
              >
                <Bot className="w-3.5 h-3.5" />
                AI Draft
              </button>
              <button
                onClick={() => {
                  setActiveTab('edit');
                  if (!editorContent && review.aiDraft) setEditorContent(review.aiDraft);
                }}
                className={`flex items-center gap-2 px-4 py-2.5 text-xs font-medium transition-colors border-b-2 ${
                  activeTab === 'edit'
                    ? 'border-slate-800 text-slate-800'
                    : 'border-transparent text-slate-500 hover:text-slate-700'
                }`}
              >
                <Pencil className="w-3.5 h-3.5" />
                Editor
              </button>
            </div>

            <div className="p-4">
              {activeTab === 'draft' ? (
                review.aiDraft ? (
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 mb-3 px-2 py-1 bg-blue-50 rounded-md w-fit">
                      <Bot className="w-3 h-3 text-blue-600" />
                      <span className="text-2xs font-medium text-blue-700">AI-Generated Response</span>
                    </div>
                    <div className="text-slate-700">{formatAiDraft(review.aiDraft)}</div>
                  </div>
                ) : (
                  <div className="text-center py-12 text-xs text-slate-400">
                    <Bot className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                    No AI draft generated for this review.
                  </div>
                )
              ) : (
                <div className="space-y-3">
                  <textarea
                    value={editorContent}
                    onChange={(e) => setEditorContent(e.target.value)}
                    className="w-full h-64 px-3 py-2.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 focus:border-accent resize-none leading-relaxed"
                    placeholder="Edit the response here..."
                  />
                  <div className="flex items-center justify-between">
                    <span className="text-2xs text-slate-400">{editorContent.length} characters</span>
                    <div className="flex items-center gap-1.5">
                      <button className="px-3 py-1.5 text-2xs font-medium text-slate-600 bg-slate-100 rounded hover:bg-slate-200 transition-colors">
                        Load AI Draft
                      </button>
                      <button className="px-3 py-1.5 text-2xs font-medium text-white bg-slate-700 rounded hover:bg-slate-600 transition-colors">
                        Save Draft
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Action Buttons */}
          <div className="grid grid-cols-2 gap-2">
            {actionButtons.map((action) => (
              <button
                key={action.label}
                className={`flex items-center gap-2 px-4 py-3 rounded-xl text-xs font-semibold transition-all ${action.variant} shadow-sm`}
              >
                <action.icon className="w-4 h-4" />
                <div className="text-left">
                  <div>{action.label}</div>
                  <div className="text-2xs opacity-70 font-normal">{action.desc}</div>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* RIGHT: Context Panel */}
        <div className="xl:col-span-3 space-y-4">
          {/* Client Info */}
          <div className="bg-white rounded-xl border border-border overflow-hidden">
            <div className="px-4 py-3 border-b border-border bg-slate-50/50">
              <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                <User className="w-4 h-4 text-slate-500" />
                Context
              </h3>
            </div>
            <div className="p-4 space-y-4">
              {/* Client */}
              <div>
                <span className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">Client</span>
                <p className="text-xs font-medium text-slate-700 mt-0.5">{client?.name}</p>
                <p className="text-2xs text-slate-400">{client?.industry} · {client?.tier}</p>
              </div>

              {/* Matter */}
              <div>
                <span className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">Matter</span>
                <p className="text-xs font-medium text-slate-700 mt-0.5">{matter?.name}</p>
                <p className="text-2xs text-slate-400">{matter?.type} · Lead: {matter?.leadAttorney}</p>
              </div>

              {/* Assignee */}
              <div>
                <span className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">Assigned To</span>
                <p className="text-xs font-medium text-slate-700 mt-0.5">{assignee?.name}</p>
                <p className="text-2xs text-slate-400">{assignee?.role}</p>
              </div>

              {/* Thread History */}
              {review.contextThread.length > 0 && (
                <div>
                  <span className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">Thread History</span>
                  <div className="mt-1.5 space-y-2">
                    {review.contextThread.map((msg) => (
                      <div key={msg.id} className={`p-2 rounded-md text-xs ${msg.role === 'user' ? 'bg-blue-50' : 'bg-slate-50'}`}>
                        <span className="text-2xs font-semibold text-slate-500 capitalize">{msg.role}</span>
                        <p className="text-slate-700 mt-0.5 line-clamp-2">{msg.content}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Internal Notes */}
          <div className="bg-white rounded-xl border border-border overflow-hidden">
            <div className="px-4 py-3 border-b border-border bg-slate-50/50 flex items-center gap-2">
              <StickyNote className="w-4 h-4 text-slate-500" />
              <h3 className="text-sm font-semibold text-slate-800">Internal Notes</h3>
            </div>
            <div className="p-3">
              <textarea
                value={internalNotes || review.internalNotes}
                onChange={(e) => setInternalNotes(e.target.value)}
                placeholder="Add internal notes..."
                className="w-full h-24 px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 focus:border-accent resize-none"
              />
            </div>
          </div>

          {/* Audit Trail */}
          <div className="bg-white rounded-xl border border-border overflow-hidden">
            <div className="px-4 py-3 border-b border-border bg-slate-50/50 flex items-center gap-2">
              <History className="w-4 h-4 text-slate-500" />
              <h3 className="text-sm font-semibold text-slate-800">Audit Trail</h3>
            </div>
            <div className="p-3 space-y-2 max-h-60 overflow-y-auto">
              {review.auditTrail.map((event, idx) => (
                <div key={event.id} className="flex items-start gap-2">
                  <div className="flex flex-col items-center">
                    <div className={`w-2 h-2 rounded-full ${
                      event.result === 'Success' ? 'bg-emerald-400' : event.result === 'Warning' ? 'bg-amber-400' : 'bg-red-400'
                    }`} />
                    {idx < review.auditTrail.length - 1 && (
                      <div className="w-px h-full bg-slate-200 mt-1" />
                    )}
                  </div>
                  <div className="pb-3">
                    <p className="text-xs text-slate-700">
                      <span className="font-medium">{event.actor}</span>{' '}
                      <span className="text-slate-500">
                        {event.action.replace('review.', '').replace('.', ' ')}
                      </span>
                    </p>
                    <p className="text-2xs text-slate-400 mt-0.5">
                      {format(new Date(event.timestamp), 'MMM d, h:mm a')}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
