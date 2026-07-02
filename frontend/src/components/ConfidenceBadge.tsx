import { cn } from '@/lib/utils';
import { CheckCircle2, AlertCircle, XCircle } from 'lucide-react';

interface ConfidenceBadgeProps {
  confidence: 'Yes' | 'Soft Yes' | 'Soft No' | 'No';
  className?: string;
  showIcon?: boolean;
  size?: 'sm' | 'md';
}

const confidenceConfig = {
  Yes: {
    bg: 'bg-emerald-50',
    text: 'text-emerald-700',
    border: 'border-emerald-200',
    icon: CheckCircle2,
    label: 'Yes',
  },
  'Soft Yes': {
    bg: 'bg-blue-50',
    text: 'text-blue-700',
    border: 'border-blue-200',
    icon: CheckCircle2,
    label: 'Soft Yes',
  },
  'Soft No': {
    bg: 'bg-amber-50',
    text: 'text-amber-700',
    border: 'border-amber-200',
    icon: AlertCircle,
    label: 'Soft No',
  },
  No: {
    bg: 'bg-red-50',
    text: 'text-red-700',
    border: 'border-red-200',
    icon: XCircle,
    label: 'No',
  },
};

export function ConfidenceBadge({ confidence, className, showIcon = true, size = 'md' }: ConfidenceBadgeProps) {
  const config = confidenceConfig[confidence];
  const Icon = config.icon;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 font-medium border rounded-full',
        size === 'sm' ? 'px-2 py-0.5 text-2xs' : 'px-2.5 py-1 text-xs',
        config.bg,
        config.text,
        config.border,
        className
      )}
      title={`AI Confidence: ${config.label}`}
    >
      {showIcon && <Icon className={cn('flex-shrink-0', size === 'sm' ? 'w-3 h-3' : 'w-3.5 h-3.5')} />}
      {config.label}
    </span>
  );
}
