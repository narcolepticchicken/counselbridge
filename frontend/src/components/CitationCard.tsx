import { cn } from '@/lib/utils';
import { FileText, ExternalLink } from 'lucide-react';
import type { Citation } from '@/types';

interface CitationCardProps {
  citation: Citation;
  className?: string;
  compact?: boolean;
}

export function CitationCard({ citation, className, compact = false }: CitationCardProps) {
  const relevancePct = Math.round(citation.relevanceScore * 100);
  const relevanceColor = relevancePct >= 90 ? 'bg-emerald-500' : relevancePct >= 70 ? 'bg-amber-500' : 'bg-red-500';

  if (compact) {
    return (
      <div className={cn('flex items-start gap-2 p-2 rounded-md bg-slate-50 border border-slate-100', className)}>
        <FileText className="w-3.5 h-3.5 text-slate-400 mt-0.5 flex-shrink-0" />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-slate-700 truncate">{citation.documentName}</span>
            <span className="text-2xs text-slate-400 flex-shrink-0">§{citation.section}</span>
          </div>
          <div className="flex items-center gap-1.5 mt-0.5">
            <div className="w-8 h-1 bg-slate-200 rounded-full overflow-hidden">
              <div className={cn('h-full rounded-full', relevanceColor)} style={{ width: `${relevancePct}%` }} />
            </div>
            <span className="text-2xs text-slate-500">{relevancePct}%</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={cn('rounded-lg border border-slate-200 bg-white overflow-hidden', className)}>
      <div className="px-3 py-2 border-b border-slate-100 bg-slate-50/50 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4 text-slate-500" />
          <span className="text-sm font-medium text-slate-800">{citation.documentName}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-2xs text-slate-500">{citation.documentId}</span>
          <button className="p-1 hover:bg-slate-200 rounded transition-colors" title="View document">
            <ExternalLink className="w-3 h-3 text-slate-400" />
          </button>
        </div>
      </div>
      <div className="px-3 py-2">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-2xs font-semibold uppercase tracking-wide text-slate-500">Section: {citation.section}</span>
          <div className="flex items-center gap-1.5">
            <div className="w-12 h-1.5 bg-slate-200 rounded-full overflow-hidden">
              <div className={cn('h-full rounded-full', relevanceColor)} style={{ width: `${relevancePct}%` }} />
            </div>
            <span className="text-2xs font-medium text-slate-600">{relevancePct}% match</span>
          </div>
        </div>
        <blockquote className="text-xs text-slate-600 italic leading-relaxed border-l-2 border-amber-300 pl-2.5 py-0.5 bg-amber-50/30">
          &ldquo;{citation.quote}&rdquo;
        </blockquote>
      </div>
    </div>
  );
}
