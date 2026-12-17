import { AlertTriangle, CloudOff, Loader2, RefreshCw } from 'lucide-react';

interface DataStateProps {
  variant: 'loading' | 'error' | 'unavailable' | 'stale';
  title: string;
  description: string;
  onRetry?: () => void;
}

export function DataState({ variant, title, description, onRetry }: DataStateProps) {
  const icon =
    variant === 'loading' ? (
      <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
    ) : variant === 'unavailable' ? (
      <CloudOff className="h-5 w-5 text-slate-400" />
    ) : (
      <AlertTriangle
        className={`h-5 w-5 ${variant === 'stale' ? 'text-amber-400' : 'text-rose-400'}`}
      />
    );

  const borderClass =
    variant === 'stale'
      ? 'border-amber-500/30 bg-amber-950/20'
      : variant === 'error'
        ? 'border-rose-500/30 bg-rose-950/20'
        : 'border-navy-700 bg-navy-900/70';

  return (
    <div className={`flex items-start justify-between gap-4 rounded-xl border p-4 ${borderClass}`}>
      <div className="flex items-start gap-3">
        <div className="mt-0.5 shrink-0">{icon}</div>
        <div>
          <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
          <p className="mt-1 text-sm text-slate-400">{description}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-sky-400/50 hover:text-white"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}
