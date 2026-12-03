import { useEffect, useMemo, useRef, useState } from "react";
import { dataSource } from "../services/dataSource";
import { backendStartedAt, useAegisSelector } from "../store/AegisProvider";

const LIVE_REFRESH_MS = 2000;

/**
 * Olaylar sayfası için sunucu taraflı olay sorgusu (GET /api/incidents).
 * Filtreleme ve sayfalama backend'de yapılır; böylece tarayıcı belleğindeki
 * son 500 olayla sınırlı kalınmaz (backend 1000 olay tutar).
 *
 * Yeni olay geldiğinde liste en fazla 2 sn'de bir yenilenir. Listede olup
 * WebSocket ile güncellenen kayıtlar (ör. paket sayısı, rapor durumu) anında yansıtılır.
 */
export function useAlertQuery(params) {
  const [result, setResult] = useState({ status: "loading", total: 0, items: [], error: null });
  const newestId = useAegisSelector((s) => s.order[0] ?? null);
  const startedAt = useAegisSelector((s) => backendStartedAt(s.stats));
  const connection = useAegisSelector((s) => s.connection);
  const incidentsById = useAegisSelector((s) => s.incidentsById);
  const [refreshKey, setRefreshKey] = useState(0);
  const lastFetchAt = useRef(0);

  const paramsKey = JSON.stringify(params);

  // Canlı tetikleyiciler: yeni olay, backend yeniden başlaması, yeniden bağlanma (kısıtlanmış).
  // İlk çizimde çalışmaz; ilk sorguyu aşağıdaki efekt zaten yapar.
  const triggersKey = `${newestId}|${startedAt}|${connection}`;
  const initialTriggers = useRef(triggersKey);
  useEffect(() => {
    if (triggersKey === initialTriggers.current) return undefined;
    initialTriggers.current = null;
    const wait = Math.max(0, LIVE_REFRESH_MS - (Date.now() - lastFetchAt.current));
    const timer = setTimeout(() => setRefreshKey((k) => k + 1), wait);
    return () => clearTimeout(timer);
  }, [triggersKey]);

  useEffect(() => {
    let cancelled = false;
    lastFetchAt.current = Date.now();
    dataSource
      .listIncidents(JSON.parse(paramsKey))
      .then((data) => !cancelled && setResult({ status: "ready", total: data.total, items: data.items, error: null }))
      .catch((error) => !cancelled && setResult((prev) => ({ ...prev, status: "error", error: error.message })));
    return () => {
      cancelled = true;
    };
  }, [paramsKey, refreshKey]);

  const items = useMemo(
    () => result.items.map((item) => {
      const live = incidentsById[item.id];
      return live ? { ...item, ...live, report: { ...item.report, ...live.report } } : item;
    }),
    [result.items, incidentsById],
  );

  return { ...result, items, retry: () => setRefreshKey((k) => k + 1) };
}
