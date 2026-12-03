import { CircleAlert, CircleCheck, CircleX, Hourglass, LoaderCircle, SkipForward, TriangleAlert } from "lucide-react";
import { FAMILY, INCIDENT_STATUS, REPORT_STATUS, SEVERITY, STATUS_COLOR } from "../../config/theme";
import { IS_MOCK } from "../../config/dataMode";

const SEVERITY_ICON = { critical: CircleAlert, high: TriangleAlert, medium: TriangleAlert, low: CircleAlert };

/** Önem seviyesi: renk + ikon + metin (renk asla tek başına değil) */
export function SeverityBadge({ severity, compact = false }) {
  const meta = SEVERITY[severity] ?? SEVERITY.low;
  const Icon = SEVERITY_ICON[severity] ?? CircleAlert;
  return (
    <span
      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide"
      style={{ color: meta.color, backgroundColor: `${meta.color}1a`, boxShadow: `inset 0 0 0 1px ${meta.color}40` }}
    >
      <Icon size={12} strokeWidth={2.5} aria-hidden />
      {!compact && meta.label}
      {compact && <span className="sr-only">{meta.label}</span>}
    </span>
  );
}

/** Saldırı ailesi: nötr etiket + kategorik renk noktası */
export function FamilyTag({ family, short = false }) {
  const meta = FAMILY[family];
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded border border-line-strong bg-surface-2 px-1.5 py-0.5 text-[11px] whitespace-nowrap text-ink"
      title={meta?.description}
    >
      <span className="size-2 rounded-full" style={{ backgroundColor: meta?.color ?? "#7a8a99" }} aria-hidden />
      {(short ? meta?.short : meta?.label) ?? family}
    </span>
  );
}

/** Olay durumu: açık olaylar nabız atan noktayla gösterilir */
export function IncidentStatusBadge({ status }) {
  const meta = INCIDENT_STATUS[status] ?? INCIDENT_STATUS.closed;
  const open = status === "open";
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px]" style={{ color: STATUS_COLOR[meta.tone] }}>
      <StatusDot status={open ? "critical" : "muted"} pulse={open} size={7} />
      {meta.label}
    </span>
  );
}

const REPORT_ICON = {
  pending: Hourglass,
  processing: LoaderCircle,
  ready: CircleCheck,
  failed: CircleX,
  skipped: SkipForward,
};

export function ReportStatusBadge({ status, withLabel = true }) {
  const meta = REPORT_STATUS[status] ?? REPORT_STATUS.pending;
  const Icon = REPORT_ICON[status] ?? Hourglass;
  const color = STATUS_COLOR[meta.tone];
  return (
    <span className="inline-flex items-center gap-1 text-[11px]" style={{ color }} title={`Rapor: ${meta.label}`}>
      <Icon size={13} className={status === "processing" ? "animate-spin" : ""} aria-hidden />
      {withLabel ? meta.label : <span className="sr-only">Rapor: {meta.label}</span>}
    </span>
  );
}

export function StatusDot({ status, pulse = false, size = 8 }) {
  const color = STATUS_COLOR[status] ?? STATUS_COLOR.muted;
  return (
    <span className="relative inline-flex" style={{ width: size, height: size }} aria-hidden>
      {pulse && (
        <span className="absolute inset-0 animate-ping rounded-full opacity-60 motion-reduce:hidden" style={{ backgroundColor: color }} />
      )}
      <span className="relative rounded-full" style={{ width: size, height: size, backgroundColor: color }} />
    </span>
  );
}

/** ÖRNEK VERİ rozeti — mock modda her zaman görünür */
export function MockBadge({ className = "" }) {
  if (!IS_MOCK) return null;
  return (
    <span
      className={`mock-stripes inline-flex items-center gap-1 rounded border border-medium/50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-medium ${className}`}
      title="Gösterilen veriler, gerçek sistemden kaydedilmiş bir oturumun tarayıcıda yeniden oynatılmasıdır; şu anki canlı veri değildir."
    >
      Örnek veri
    </span>
  );
}
