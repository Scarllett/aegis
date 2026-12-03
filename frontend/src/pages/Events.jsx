import { useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useAlertQuery } from "../hooks/useAlertQuery";
import { useAlertDrawer } from "../hooks/useAlertDrawer";
import { ASSETS } from "../config/portAssets";
import { FAMILY, FAMILY_ORDER, INCIDENT_STATUS, SEVERITY, SEVERITY_ORDER } from "../config/theme";
import { formatNumber } from "../utils/format";
import Card from "../components/ui/Card";
import AlertTable from "../components/alerts/AlertTable";
import { EmptyState, ErrorState, Skeleton } from "../components/ui/States";

const PAGE_SIZE = 25;

function Select({ label, value, onChange, options }) {
  return (
    <label className="flex flex-col gap-1 text-[10px] font-semibold uppercase tracking-wider text-muted">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-line-strong bg-surface-2 px-2 py-1.5 text-[13px] font-normal normal-case tracking-normal text-ink"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </label>
  );
}

export default function Events() {
  const { openId, open } = useAlertDrawer();
  const [params, setParams] = useSearchParams();

  const filters = {
    family: params.get("aile") ?? "",
    severity: params.get("severity") ?? "",
    asset: params.get("varlik") ?? "",
    status: params.get("durum") ?? "",
  };
  const page = Math.max(1, Number(params.get("sayfa") ?? 1));

  const query = {
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
    ...(filters.family && { family: filters.family }),
    ...(filters.severity && { severity: filters.severity }),
    ...(filters.asset && { asset: filters.asset }),
    ...(filters.status && { status: filters.status }),
  };
  const result = useAlertQuery(query);

  const setFilter = (key, value) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(key, value);
      else next.delete(key);
      next.delete("sayfa");
      return next;
    });

  const setPage = (value) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("sayfa", String(value));
      return next;
    });

  const pageCount = Math.max(1, Math.ceil(result.total / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pageItems = result.items;
  const hasFilters = Object.values(filters).some(Boolean);

  return (
    <div className="space-y-3">
      <Card bodyClassName="p-3">
        <div className="flex flex-wrap items-end gap-3">
          <Select label="Aile" value={filters.family} onChange={(v) => setFilter("aile", v)}
            options={[{ value: "", label: "Tümü" }, ...FAMILY_ORDER.map((f) => ({ value: f, label: FAMILY[f].label }))]} />
          <Select label="Önem" value={filters.severity} onChange={(v) => setFilter("severity", v)}
            options={[{ value: "", label: "Tümü" }, ...SEVERITY_ORDER.map((s) => ({ value: s, label: SEVERITY[s].label }))]} />
          <Select label="Varlık" value={filters.asset} onChange={(v) => setFilter("varlik", v)}
            options={[{ value: "", label: "Tümü" }, ...ASSETS.map((a) => ({ value: a.id, label: a.short }))]} />
          <Select label="Durum" value={filters.status} onChange={(v) => setFilter("durum", v)}
            options={[{ value: "", label: "Tümü" }, ...Object.entries(INCIDENT_STATUS).map(([k, m]) => ({ value: k, label: m.label }))]} />
          {hasFilters && (
            <button
              type="button"
              onClick={() => setParams(openId ? { olay: openId } : {})}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1.5 text-[12px] text-ink-2 hover:bg-surface-2 hover:text-ink"
            >
              <X size={13} aria-hidden /> Filtreleri temizle
            </button>
          )}
        </div>
      </Card>

      <Card
        title="Olaylar"
        subtitle={`${formatNumber(result.total)} olay${hasFilters ? " filtreye uyuyor" : ""} · her olay aynı kaynaktan aynı varlığa gelen saldırı paketlerini toplar`}
        bodyClassName="p-0"
      >
        {result.status === "error" && !pageItems.length ? (
          <ErrorState detail={result.error} onRetry={result.retry} />
        ) : result.status === "loading" ? (
          <div className="space-y-2 p-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-8" />)}</div>
        ) : pageItems.length ? (
          <AlertTable incidents={pageItems} onOpen={open} selectedId={openId} />
        ) : (
          <EmptyState title={hasFilters ? "Filtrelere uyan olay yok" : "Henüz olay yok"} hint={hasFilters ? "Filtreleri gevşetmeyi deneyin." : undefined} />
        )}

        {pageCount > 1 && (
          <nav className="flex items-center justify-between border-t border-line px-3 py-2 text-[12px] text-ink-2" aria-label="Sayfalama">
            <span className="tabular">Sayfa {currentPage} / {pageCount}</span>
            <div className="flex gap-1">
              <button type="button" disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}
                className="rounded border border-line-strong p-1 enabled:hover:bg-surface-2 disabled:opacity-40" aria-label="Önceki sayfa">
                <ChevronLeft size={14} />
              </button>
              <button type="button" disabled={currentPage >= pageCount} onClick={() => setPage(currentPage + 1)}
                className="rounded border border-line-strong p-1 enabled:hover:bg-surface-2 disabled:opacity-40" aria-label="Sonraki sayfa">
                <ChevronRight size={14} />
              </button>
            </div>
          </nav>
        )}
      </Card>
    </div>
  );
}
