import { CircleX, Inbox, RefreshCw } from "lucide-react";

export function Skeleton({ className = "" }) {
  return <div className={`animate-pulse rounded bg-surface-3 motion-reduce:animate-none ${className}`} />;
}

export function EmptyState({ icon: Icon = Inbox, title, hint, className = "" }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-2 py-10 text-center ${className}`}>
      <Icon size={28} className="text-muted" aria-hidden />
      <p className="text-sm text-ink-2">{title}</p>
      {hint && <p className="max-w-xs text-xs text-muted">{hint}</p>}
    </div>
  );
}

export function ErrorState({ title = "Veri yüklenemedi", detail, onRetry, className = "" }) {
  return (
    <div role="alert" className={`flex flex-col items-center justify-center gap-2 py-10 text-center ${className}`}>
      <CircleX size={28} className="text-critical" aria-hidden />
      <p className="text-sm text-ink">{title}</p>
      {detail && <p className="max-w-sm font-mono text-xs text-muted">{detail}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-1 inline-flex items-center gap-1.5 rounded border border-line-strong px-3 py-1 text-xs text-ink hover:bg-surface-2"
        >
          <RefreshCw size={12} aria-hidden /> Yeniden dene
        </button>
      )}
    </div>
  );
}
