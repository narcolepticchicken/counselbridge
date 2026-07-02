import { cn } from '@/lib/utils';

interface StatusBadgeProps {
  status: string;
  className?: string;
  size?: 'sm' | 'md';
}

const statusConfig: Record<string, { bg: string; text: string; dot?: string }> = {
  // Review statuses
  Pending: { bg: 'bg-slate-100', text: 'text-slate-700', dot: 'bg-slate-400' },
  'In Review': { bg: 'bg-blue-50', text: 'text-blue-700', dot: 'bg-blue-500' },
  Approved: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Rejected: { bg: 'bg-red-50', text: 'text-red-700', dot: 'bg-red-500' },
  'Needs Info': { bg: 'bg-amber-50', text: 'text-amber-700', dot: 'bg-amber-500' },
  // Priority
  Critical: { bg: 'bg-red-100', text: 'text-red-800', dot: 'bg-red-600' },
  High: { bg: 'bg-orange-100', text: 'text-orange-800', dot: 'bg-orange-500' },
  Medium: { bg: 'bg-yellow-100', text: 'text-yellow-800', dot: 'bg-yellow-500' },
  Low: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
  // Document statuses
  Active: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Archived: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
  Processing: { bg: 'bg-blue-50', text: 'text-blue-700', dot: 'bg-blue-400' },
  Error: { bg: 'bg-red-50', text: 'text-red-700', dot: 'bg-red-500' },
  // Client statuses
  Inactive: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
  Onboarding: { bg: 'bg-indigo-50', text: 'text-indigo-700', dot: 'bg-indigo-500' },
  // Matter statuses
  Open: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Closed: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
  'On Hold': { bg: 'bg-amber-50', text: 'text-amber-700', dot: 'bg-amber-500' },
  // General
  Connected: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Disconnected: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
  Success: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Failure: { bg: 'bg-red-50', text: 'text-red-700', dot: 'bg-red-500' },
  Warning: { bg: 'bg-amber-50', text: 'text-amber-700', dot: 'bg-amber-500' },
};

export function StatusBadge({ status, className, size = 'md' }: StatusBadgeProps) {
  const config = statusConfig[status] || { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' };

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 font-medium rounded-full',
        size === 'sm' ? 'px-2 py-0.5 text-2xs' : 'px-2.5 py-1 text-xs',
        config.bg,
        config.text,
        className
      )}
    >
      {config.dot && (
        <span className={cn('rounded-full flex-shrink-0', size === 'sm' ? 'w-1 h-1' : 'w-1.5 h-1.5', config.dot)} />
      )}
      {status}
    </span>
  );
}
