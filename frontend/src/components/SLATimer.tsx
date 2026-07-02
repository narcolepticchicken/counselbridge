import { useState, useEffect } from 'react';
import { cn } from '@/lib/utils';
import { Clock, AlertTriangle } from 'lucide-react';

interface SLATimerProps {
  deadline: string;
  className?: string;
  showIcon?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

function getTimeRemaining(deadline: string): { hours: number; minutes: number; seconds: number; total: number; percent: number } {
  const total = new Date(deadline).getTime() - Date.now();
  const originalDuration = 24 * 60 * 60 * 1000; // Assume 24h baseline
  const percent = Math.max(0, Math.min(100, (total / originalDuration) * 100));

  if (total <= 0) {
    return { hours: 0, minutes: 0, seconds: 0, total: 0, percent: 0 };
  }

  const hours = Math.floor(total / (1000 * 60 * 60));
  const minutes = Math.floor((total % (1000 * 60 * 60)) / (1000 * 60));
  const seconds = Math.floor((total % (1000 * 60)) / 1000);

  return { hours, minutes, seconds, total, percent };
}

function getSLAColor(total: number): { bg: string; text: string; border: string; bar: string; label: string } {
  if (total <= 0) {
    return {
      bg: 'bg-red-50',
      text: 'text-red-700',
      border: 'border-red-200',
      bar: 'bg-red-500',
      label: 'BREACHED',
    };
  }
  if (total < 60 * 60 * 1000) {
    return {
      bg: 'bg-red-50',
      text: 'text-red-700',
      border: 'border-red-200',
      bar: 'bg-red-500',
      label: 'CRITICAL',
    };
  }
  if (total < 4 * 60 * 60 * 1000) {
    return {
      bg: 'bg-amber-50',
      text: 'text-amber-700',
      border: 'border-amber-200',
      bar: 'bg-amber-500',
      label: 'WARNING',
    };
  }
  return {
    bg: 'bg-emerald-50',
    text: 'text-emerald-700',
    border: 'border-emerald-200',
    bar: 'bg-emerald-500',
    label: 'OK',
  };
}

export function SLATimer({ deadline, className, showIcon = true, size = 'md' }: SLATimerProps) {
  const [time, setTime] = useState(() => getTimeRemaining(deadline));

  useEffect(() => {
    const interval = setInterval(() => {
      setTime(getTimeRemaining(deadline));
    }, 1000);
    return () => clearInterval(interval);
  }, [deadline]);

  const colors = getSLAColor(time.total);
  const isBreached = time.total <= 0;

  const formatTime = () => {
    if (isBreached) return 'SLA Breached';
    const parts: string[] = [];
    if (time.hours > 0) parts.push(`${time.hours}h`);
    if (time.minutes > 0 || time.hours > 0) parts.push(`${time.minutes}m`);
    parts.push(`${time.seconds}s`);
    return parts.join(' ');
  };

  if (size === 'sm') {
    return (
      <span className={cn('inline-flex items-center gap-1 text-2xs font-medium', isBreached ? 'text-red-600' : time.total < 4 * 60 * 60 * 1000 ? 'text-amber-600' : 'text-emerald-600', className)}>
        {showIcon && (isBreached ? <AlertTriangle className="w-3 h-3" /> : <Clock className="w-3 h-3" />)}
        {formatTime()}
      </span>
    );
  }

  return (
    <div className={cn('rounded-lg border', colors.bg, colors.border, className)}>
      <div className="flex items-center justify-between px-2.5 py-1.5">
        <span className={cn('flex items-center gap-1.5 text-xs font-semibold', colors.text)}>
          {showIcon && (isBreached ? <AlertTriangle className="w-3.5 h-3.5" /> : <Clock className="w-3.5 h-3.5" />)}
          {formatTime()}
        </span>
        {size === 'lg' && (
          <span className={cn('text-2xs font-bold uppercase tracking-wide', colors.text)}>{colors.label}</span>
        )}
      </div>
      {size === 'lg' && (
        <div className="mx-2.5 mb-1.5 h-1 bg-white/50 rounded-full overflow-hidden">
          <div
            className={cn('h-full rounded-full transition-all duration-1000', colors.bar)}
            style={{ width: `${time.percent}%` }}
          />
        </div>
      )}
    </div>
  );
}
