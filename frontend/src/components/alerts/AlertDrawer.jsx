import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Copy, X } from "lucide-react";
import { useAegisSelector } from "../../store/AegisProvider";
import ErrorBoundary from "../layout/ErrorBoundary";
import { useAlertDrawer } from "../../hooks/useAlertDrawer";
import { dataSource } from "../../services/dataSource";
import { ASSET_BY_ID, resolveAssetId } from "../../config/portAssets";
import { ATTACK_TYPE, EVIDENCE, FAMILY, SEVERITY, peerLabel, targetLabel } from "../../config/theme";
import { formatDateTime, formatNumber, formatPercent, formatTime } from "../../utils/format";
import { FamilyTag, IncidentStatusBadge, MockBadge, SeverityBadge } from "../ui/Badges";
import { ErrorState, Skeleton } from "../ui/States";
import ReportPanel from "../report/ReportPanel";

function Section({ title, children }) {
  return (
    <section className="space-y-2">
      <h3 className="text-[10px] font-semibold uppercase tracking-wider text-muted">{title}</h3>
      {children}
    </section>
  );
}

/** Olaydaki tür dağılımı: model bir olayda farklı türler tahmin edebilir; çoğunluk aileyi belirler. */
function TypeBars({ types, packets }) {
  const rows = Object.entries(types ?? {}).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return <p className="text-xs text-muted">Tür bilgisi yok.</p>;
  return (
    <ul className="space-y-1.5">
      {rows.map(([type, n]) => (
        <li key={type} className="grid grid-cols-[8.5rem_1fr_3.5rem] items-center gap-2 text-[12px]">
          <span className="truncate text-ink-2" title={type}>{ATTACK_TYPE[type] ?? type}</span>
          <span className="h-2 overflow-hidden rounded-sm bg-surface-3" aria-hidden>
            <span className="block h-full rounded-sm bg-accent/70" style={{ width: `${(n / packets) * 100}%` }} />
          </span>
          <span className="text-right font-mono text-ink-2 tabular">{formatNumber(n)}</span>
        </li>
      ))}
    </ul>
  );
}

function DetailBody({ incident, queuePosition }) {
  const asset = ASSET_BY_ID[resolveAssetId(incident)] ?? incident.asset;
  const evidence = Object.entries(incident.evidence ?? {}).sort((a, b) => b[1] - a[1]);
  const samples = [...(incident.samples ?? [])].reverse();

  return (
    <div className="space-y-5 p-4">
      <Section title="Hedef varlık">
        <div className="rounded-md border border-line bg-surface-2 p-3">
          <p className="text-[13px] font-medium text-ink">{asset?.name ?? "Envanterde olmayan varlık"}</p>
          <p className="text-[11px] text-muted">
            {asset ? `${asset.zone} · Kritiklik: ${SEVERITY[asset.criticality]?.label}` : "Varlık eşlemesi yok"}
            {incident.asset_role && <> · {incident.asset_role}</>}
          </p>
          <p className="mt-2 flex flex-wrap items-center gap-1.5 font-mono text-[12px] text-ink-2">
            {peerLabel(incident.peer)} <ArrowRight size={12} className="text-muted" aria-label="hedef" />
            {targetLabel(incident.target)}{incident.target_port && `:${incident.target_port}`}
          </p>
        </div>
      </Section>

      <Section title="Önem gerekçesi">
        <ul className="list-disc space-y-0.5 pl-5 text-[12px] text-ink-2 marker:text-muted">
          {(incident.severity_reasons ?? []).map((r) => <li key={r}>{r}</li>)}
        </ul>
      </Section>

      <Section title={`Tespit · ${formatNumber(incident.packets)} paket · ortalama güven ${formatPercent(incident.mean_confidence, 1)}`}>
        <TypeBars types={incident.types} packets={incident.packets} />
        <div className="flex flex-wrap gap-1.5 pt-1">
          {evidence.length ? evidence.map(([key, n]) => (
            <span key={key} className="rounded border border-line-strong px-1.5 py-0.5 text-[11px] text-ink-2">
              {EVIDENCE[key] ?? key} <span className="font-mono text-muted">×{n}</span>
            </span>
          )) : <span className="text-[11px] text-muted">Ek kanıt yok: karar model tahminine dayanıyor.</span>}
        </div>
      </Section>

      {samples.length > 0 && (
        <Section title={`Son ${samples.length} paket (ham içerik gösterilmez)`}>
          <div className="max-h-48 overflow-y-auto rounded border border-line">
            <table className="w-full text-[11px]">
              <tbody>
                {samples.map((p, i) => (
                  <tr key={i} className="border-b border-line/60 font-mono text-ink-2">
                    <td className="px-2 py-1 text-muted tabular">{formatTime(new Date(p.t * 1000).toISOString())}</td>
                    <td className="px-2 py-1">{ATTACK_TYPE[p.type] ?? p.type}</td>
                    <td className="px-2 py-1 text-right tabular">{formatPercent(p.confidence)}</td>
                    <td className="px-2 py-1">{p.src_ip ?? "—"}</td>
                    <td className="px-2 py-1 text-muted">{p.dst_port ? `:${p.dst_port}` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <ReportPanel report={incident.report} queuePosition={queuePosition} />
    </div>
  );
}

export default function AlertDrawer() {
  const { openId, close } = useAlertDrawer();
  const [detail, setDetail] = useState({ id: null, data: null, error: null });
  const closeRef = useRef(null);
  const panelRef = useRef(null);

  const summary = useAegisSelector((s) => (openId ? s.incidentsById[openId] ?? null : null));
  // Kuyruktaki sıra: ilkel değer döndüren seçici (yalnızca değişince yeniden çizer)
  const queuePosition = useAegisSelector((s) => {
    const current = openId ? s.incidentsById[openId] : null;
    if (current?.report?.status !== "pending") return null;
    let position = 0;
    for (const id of s.order) {
      const other = s.incidentsById[id];
      if (other.report?.status === "pending" && other.opened_at_iso <= current.opened_at_iso) position += 1;
    }
    return position;
  });
  const summaryStatus = `${summary?.report?.status}|${summary?.status}`;

  // Panel açılınca ve rapor durumu değişince tam kaydı getir
  useEffect(() => {
    if (!openId) return undefined;
    let cancelled = false;
    dataSource
      .getIncident(openId)
      .then((data) => !cancelled && setDetail({ id: openId, data, error: null }))
      .catch((error) => !cancelled && setDetail({ id: openId, data: null, error: error.message }));
    return () => {
      cancelled = true;
    };
  }, [openId, summaryStatus]);

  // Erişilebilirlik: açılınca odağı panele al, Tab ile odağı panel içinde tut,
  // Esc ile kapat ve kapanınca odağı önceki öğeye geri ver.
  useEffect(() => {
    if (!openId) return undefined;
    const previouslyFocused = document.activeElement;
    closeRef.current?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") {
        close();
        return;
      }
      if (e.key !== "Tab" || !panelRef.current) return;
      const focusables = panelRef.current.querySelectorAll(
        'button:not([disabled]), a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      );
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      } else if (!panelRef.current.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      if (previouslyFocused instanceof HTMLElement && document.contains(previouslyFocused)) previouslyFocused.focus();
    };
  }, [openId, close]);

  const fetched = detail.id === openId ? detail.data : null;
  const alert = useMemo(() => {
    if (!fetched && !summary) return null;
    // Store'daki özet daha günceldir (WebSocket); örnek paketler, gerekçe ve rapor metni tam kayıttan gelir
    return {
      ...fetched, ...summary,
      samples: fetched?.samples ?? summary?.samples, severity_reasons: fetched?.severity_reasons ?? summary?.severity_reasons,
      types: summary?.types ?? fetched?.types, evidence: summary?.evidence ?? fetched?.evidence,
      report: { ...fetched?.report, ...summary?.report },
    };
  }, [fetched, summary]);

  const loading = openId && !alert && !detail.error;
  const notFound = openId && !alert && detail.id === openId && detail.error;

  return (
    <AnimatePresence>
      {openId && (
        <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
          <motion.button
            type="button"
            className="absolute inset-0 bg-black/50"
            onClick={close}
            aria-label="Paneli kapat"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          />
          <motion.aside
            ref={panelRef}
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "tween", duration: 0.22 }}
            className="relative flex h-full w-full flex-col border-l border-line-strong bg-surface shadow-2xl sm:w-[520px]"
          >
            <header className="flex items-start gap-3 border-b border-line px-4 py-3" style={{ boxShadow: alert ? `inset 0 3px 0 ${SEVERITY[alert.severity]?.color}` : undefined }}>
              <div className="min-w-0 flex-1 space-y-1.5">
                {alert ? (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={alert.severity} />
                      <FamilyTag family={alert.family} />
                      <IncidentStatusBadge status={alert.status} />
                      <MockBadge />
                    </div>
                    <h2 id="drawer-title" className="text-[15px] font-semibold text-ink">
                      {FAMILY[alert.family]?.label ?? alert.family} olayı · {alert.asset?.short ?? "eşlenmemiş varlık"}
                    </h2>
                    <p className="flex items-center gap-2 font-mono text-[11px] text-muted">
                      {formatDateTime(alert.opened_at_iso)}{alert.closed_at_iso && ` – ${formatTime(alert.closed_at_iso)}`} · {alert.id}
                      <button
                        type="button"
                        onClick={() => navigator.clipboard?.writeText(window.location.href)}
                        className="inline-flex items-center gap-1 text-ink-2 hover:text-ink"
                        title="Bu olayın bağlantısını kopyala"
                      >
                        <Copy size={11} aria-hidden /> bağlantı
                      </button>
                    </p>
                  </>
                ) : (
                  <h2 id="drawer-title" className="text-[15px] font-semibold text-ink">Olay detayı</h2>
                )}
              </div>
              <button ref={closeRef} type="button" onClick={close} className="rounded p-1 text-ink-2 hover:bg-surface-2 hover:text-ink" aria-label="Paneli kapat">
                <X size={18} />
              </button>
            </header>

            <div className="min-h-0 flex-1 overflow-y-auto">
              {loading && (
                <div className="space-y-3 p-4">
                  <Skeleton className="h-16" />
                  <Skeleton className="h-32" />
                  <Skeleton className="h-48" />
                </div>
              )}
              {notFound && (
                <ErrorState
                  title="Olay bulunamadı"
                  detail="Bu olay backend yeniden başlatıldığı için silinmiş ya da son 1000 olayın dışında kalmış olabilir."
                />
              )}
              {alert && (
                <ErrorBoundary key={alert.id}>
                  <DetailBody incident={alert} queuePosition={queuePosition} />
                </ErrorBoundary>
              )}
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
