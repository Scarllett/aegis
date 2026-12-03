import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CircleAlert, X } from "lucide-react";
import { useAegisActions, useAegisSelector } from "../../store/AegisProvider";
import { useAlertDrawer } from "../../hooks/useAlertDrawer";
import { ASSET_BY_ID, resolveAssetId } from "../../config/portAssets";
import { FAMILY, peerLabel } from "../../config/theme";
import { formatTime } from "../../utils/format";

const VISIBLE_FOR_MS = 60_000;

function latestCritical(s) {
  const id = s.order.find((incidentId) => s.incidentsById[incidentId]?.severity === "critical");
  return id ? s.incidentsById[id] : null;
}

/** Son 60 sn içinde açılan en yeni kritik olayı gösterir; kapatılabilir. */
export default function CriticalBanner() {
  const actions = useAegisActions();
  const alert = useAegisSelector(latestCritical);
  const dismissedId = useAegisSelector((s) => s.dismissedBannerId);
  const { open } = useAlertDrawer();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);

  const visible =
    alert &&
    alert.id !== dismissedId &&
    now - new Date(alert.opened_at_iso).getTime() < VISIBLE_FOR_MS;
  const asset = alert ? ASSET_BY_ID[resolveAssetId(alert)] : null;

  return (
    <AnimatePresence initial={false}>
      {visible && (
        <motion.div
          key={alert.id}
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="overflow-hidden"
          role="alert"
        >
          <div className="flex items-center gap-3 border-b border-critical/40 bg-critical/10 px-4 py-2 text-[13px]">
            <CircleAlert size={16} className="shrink-0 text-critical" aria-hidden />
            <span className="font-bold uppercase tracking-wide text-critical">Kritik</span>
            <span className="min-w-0 truncate text-ink">
              {FAMILY[alert.family]?.label ?? alert.family} ({peerLabel(alert.peer)}) →{" "}
              <strong>{asset?.name ?? "Eşlenmemiş varlık"}</strong>
              <span className="ml-2 font-mono text-xs text-ink-2">{formatTime(alert.opened_at_iso)}</span>
            </span>
            <button
              type="button"
              onClick={() => open(alert.id)}
              className="ml-auto shrink-0 rounded border border-critical/50 px-2.5 py-0.5 text-xs font-semibold text-critical hover:bg-critical/15"
            >
              İncele
            </button>
            <button
              type="button"
              onClick={() => actions.dismissBanner(alert.id)}
              className="shrink-0 rounded p-0.5 text-ink-2 hover:text-ink"
              aria-label="Uyarıyı kapat"
            >
              <X size={15} />
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
