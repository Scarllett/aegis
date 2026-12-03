import { useEffect } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { useAegisActions, useAegisSelector } from "../../store/AegisProvider";
import { useAlertDrawer } from "../../hooks/useAlertDrawer";
import { ASSET_BY_ID, resolveAssetId } from "../../config/portAssets";
import { SEVERITY } from "../../config/theme";
import { FamilyTag, SeverityBadge } from "../ui/Badges";

const MAX_VISIBLE = 3;
const LIFETIME_MS = { critical: 9000, high: 6000 };

/**
 * Kritik ve yüksek önemli YENİ OLAYLAR için bildirim. Alarm yorgunluğunu önlemek için
 * en fazla 3 bildirim görünür; fazlası "+N yeni olay" olarak gruplanır.
 */
export default function Toaster() {
  const actions = useAegisActions();
  const toasts = useAegisSelector((s) => s.toasts);
  const incidentsById = useAegisSelector((s) => s.incidentsById);
  const { open } = useAlertDrawer();

  useEffect(() => {
    if (!toasts.length) return undefined;
    const timers = toasts.map((toast) => {
      const remaining = (LIFETIME_MS[toast.severity] ?? LIFETIME_MS.high) - (Date.now() - toast.at);
      return setTimeout(() => actions.dismissToast(toast.id), Math.max(remaining, 0));
    });
    return () => timers.forEach(clearTimeout);
  }, [toasts, actions]); // zamanlayıcılar yalnızca bildirim listesi değişince kurulur

  const visible = toasts.slice(-MAX_VISIBLE).reverse();
  const hidden = toasts.length - visible.length;

  return (
    <div className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2" aria-live="polite">
      <AnimatePresence initial={false}>
        {visible.map((toast) => {
          const alert = incidentsById[toast.incidentId];
          if (!alert) return null;
          const asset = ASSET_BY_ID[resolveAssetId(alert)];
          const color = SEVERITY[alert.severity]?.color;
          return (
            <motion.div
              key={toast.id}
              layout
              initial={{ opacity: 0, x: 40 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 40 }}
              transition={{ duration: 0.2 }}
              className="pointer-events-auto rounded-md border border-line-strong bg-surface-2 p-3 shadow-xl shadow-black/40"
              style={{ boxShadow: `inset 3px 0 0 ${color}` }}
            >
              <div className="flex items-start gap-2">
                <button type="button" onClick={() => { open(alert.id); actions.dismissToast(toast.id); }} className="min-w-0 flex-1 text-left">
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={alert.severity} />
                    <FamilyTag family={alert.family} />
                  </div>
                  <p className="mt-1.5 truncate text-[13px] text-ink">{asset?.name ?? "Eşlenmemiş varlık"}</p>
                  <p className="text-[11px] text-muted">Detay için tıklayın</p>
                </button>
                <button type="button" onClick={() => actions.dismissToast(toast.id)} className="rounded p-0.5 text-muted hover:text-ink" aria-label="Bildirimi kapat">
                  <X size={14} />
                </button>
              </div>
            </motion.div>
          );
        })}
      </AnimatePresence>
      {hidden > 0 && (
        <button
          type="button"
          onClick={actions.clearToasts}
          className="pointer-events-auto self-end rounded-full border border-line-strong bg-surface-2 px-3 py-1 text-[11px] text-ink-2 hover:text-ink"
        >
          +{hidden} yeni olay · tümünü kapat
        </button>
      )}
    </div>
  );
}
