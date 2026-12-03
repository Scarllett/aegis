import { useEffect, useMemo, useState } from "react";
import { useIncidentList } from "../store/AegisProvider";
import { ASSETS, resolveAssetId } from "../config/portAssets";
import { SEVERITY } from "../config/theme";

export const ASSET_WINDOW_MINUTES = 15;

/**
 * Her liman varlığı için son 15 dakikada açılan (veya hâlâ açık) olay sayısı ve en kötü önem.
 * status: "ok" (olay yok) | önem seviyesi anahtarı
 */
export function useAssetStatus() {
  const alerts = useIncidentList();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  return useMemo(() => {
    const since = now - ASSET_WINDOW_MINUTES * 60 * 1000;
    const byAsset = Object.fromEntries(
      ASSETS.map((a) => [a.id, { asset: a, recent: 0, total: 0, worst: null, last: null }]),
    );
    for (const alert of alerts) {
      const entry = byAsset[resolveAssetId(alert)];
      if (!entry) continue;
      entry.total += 1;
      if (!entry.last) entry.last = alert;
      if (alert.status === "open" || new Date(alert.opened_at_iso).getTime() >= since) {
        entry.recent += 1;
        if (!entry.worst || SEVERITY[alert.severity].rank > SEVERITY[entry.worst].rank) entry.worst = alert.severity;
      }
    }
    return ASSETS.map((a) => ({ ...byAsset[a.id], status: byAsset[a.id].worst ?? "ok" }));
  }, [alerts, now]);
}
