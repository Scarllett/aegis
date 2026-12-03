/**
 * Uygulama durumu: OLAYLAR (backend v3: paketlerden oluşan saldırı olayları), istatistikler,
 * sistem sağlığı, bağlantı ve bildirimler. Backend olayları ({type, data, ts}) burada işlenir.
 * Paneldeki "alarm" kelimesi olay anlamında kullanılır.
 *
 * Performans: durum React context'i yerine küçük bir dış store'da tutulur.
 * Bileşenler useAegisSelector ile yalnızca ihtiyaç duydukları parçaya abone
 * olur; örneğin her saniyelik istatistik güncellemesi menüyü yeniden çizmez.
 */

import { createContext, useContext, useEffect, useMemo, useRef, useSyncExternalStore } from "react";
import { dataSource } from "../services/dataSource";

const MAX_INCIDENTS_IN_MEMORY = 500;
const HEALTH_POLL_MS = 10000;
const TOAST_SEVERITIES = new Set(["critical", "high"]);
const REPORT_STAGE = { pending: 0, processing: 1, ready: 2, failed: 2, skipped: 2 };
const statusRank = (status) => REPORT_STAGE[status] ?? -1;

const initialState = {
  connection: "connecting",
  initialLoad: "loading", // loading | ready | error
  loadError: null,
  incidentsById: {},
  order: [], // en yeni önce
  stats: null,
  health: null,
  healthError: null,
  lastEventAt: null,
  toasts: [],
  dismissedBannerId: null,
};

/**
 * Backend yeniden başlatıldıysa (bellek içi depo sıfırlandığı için started_at değişir)
 * eski olaylar ekranda bırakılmaz; aksi hâlde sayaçlarla liste tutarsız olur.
 */
export const backendStartedAt = (stats) => stats?.traffic?.started_at ?? null;

function resetIfBackendRestarted(state, incomingStats) {
  const previous = backendStartedAt(state.stats);
  const incoming = backendStartedAt(incomingStats);
  if (previous && incoming && incoming !== previous) {
    return { ...state, incidentsById: {}, order: [], toasts: [], dismissedBannerId: null };
  }
  return state;
}

/**
 * Liste/akış olayları hafif özet, report.updated ve detay isteği tam kayıt taşır.
 * Birleştirmede tam kayıttaki alanlar (örnek paketler, rapor metni) korunur.
 */
function upsertIncident(state, incident) {
  const existing = state.incidentsById[incident.id];
  const merged = existing
    ? { ...existing, ...incident, report: { ...existing.report, ...incident.report } }
    : incident;
  const incidentsById = { ...state.incidentsById, [incident.id]: merged };
  let order = state.order;
  if (!existing) {
    order = [incident.id, ...state.order];
    if (order.length > MAX_INCIDENTS_IN_MEMORY) {
      for (const removed of order.slice(MAX_INCIDENTS_IN_MEMORY)) delete incidentsById[removed];
      order = order.slice(0, MAX_INCIDENTS_IN_MEMORY);
    }
  }
  return { ...state, incidentsById, order };
}

export function reducer(state, action) {
  switch (action.type) {
    case "connection":
      return state.connection === action.status ? state : { ...state, connection: action.status };
    case "snapshot": {
      const current = resetIfBackendRestarted(state, action.stats);
      let next = { ...current, stats: action.stats, initialLoad: "ready", loadError: null };
      // Liste en yeniden eskiye gelir; sırayı korumak için tersten ekle.
      // Var olan kayıt yalnızca rapor durumu daha ileri bir aşamadaysa güncellenir
      // (WebSocket'ten gelmiş daha güncel bir kaydın üzerine eski veri yazılmaz).
      const fresh = action.incidents.filter((incident) => {
        const existing = current.incidentsById[incident.id];
        return !existing || statusRank(incident.report?.status) > statusRank(existing.report?.status)
          || (existing.status === "open" && incident.status === "closed");
      });
      for (const incident of [...fresh].reverse()) next = upsertIncident(next, incident);
      next.order = [...next.order].sort(
        (a, b) => next.incidentsById[b].opened_at_iso.localeCompare(next.incidentsById[a].opened_at_iso),
      );
      return next;
    }
    case "snapshotError":
      return { ...state, initialLoad: "error", loadError: action.error };
    case "health":
      return { ...state, health: action.health, healthError: null };
    case "healthError":
      return { ...state, healthError: action.error };
    case "event": {
      const { type, data, ts } = action.message;
      const base = { ...state, lastEventAt: ts };
      if (type === "hello" || type === "stats.updated") {
        const stats = type === "hello" ? data.stats : data;
        return { ...resetIfBackendRestarted(base, stats), stats };
      }
      if (type === "incident.created") {
        const isNew = !state.incidentsById[data.id];
        const next = upsertIncident(base, data);
        if (isNew && TOAST_SEVERITIES.has(data.severity)) {
          const toast = { id: data.id, incidentId: data.id, severity: data.severity, at: Date.now() };
          next.toasts = [...state.toasts, toast].slice(-20);
        }
        return next;
      }
      if (type === "incident.updated" || type === "incident.closed" || type === "report.updated") {
        return upsertIncident(base, data);
      }
      return base;
    }
    case "dismissToast":
      return { ...state, toasts: state.toasts.filter((t) => t.id !== action.id) };
    case "clearToasts":
      return { ...state, toasts: [] };
    case "dismissBanner":
      return { ...state, dismissedBannerId: action.id };
    default:
      return state;
  }
}

/** useSyncExternalStore ile kullanılan minimal store */
function createStore() {
  let state = initialState;
  const listeners = new Set();
  return {
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    dispatch(action) {
      const next = reducer(state, action);
      if (next !== state) {
        state = next;
        listeners.forEach((listener) => listener());
      }
    },
  };
}

const StoreContext = createContext(null);

export function AegisProvider({ children }) {
  const storeRef = useRef(null);
  if (!storeRef.current) storeRef.current = createStore();
  const store = storeRef.current;

  const api = useMemo(() => {
    let snapshotOk = false;
    const loadSnapshot = async () => {
      try {
        const [stats, list] = await Promise.all([
          dataSource.getStats(),
          dataSource.listIncidents({ limit: 200 }),
        ]);
        snapshotOk = true;
        store.dispatch({ type: "snapshot", stats, incidents: list.items });
      } catch (error) {
        snapshotOk = false;
        store.dispatch({ type: "snapshotError", error: error.message });
      }
    };
    return {
      store,
      loadSnapshot,
      isSnapshotOk: () => snapshotOk,
      actions: {
        retry: loadSnapshot,
        dismissToast: (id) => store.dispatch({ type: "dismissToast", id }),
        clearToasts: () => store.dispatch({ type: "clearToasts" }),
        dismissBanner: (id) => store.dispatch({ type: "dismissBanner", id }),
      },
    };
  }, [store]);

  // Anlık görüntü + canlı akış. Bağlantı her yeniden kurulduğunda (veya ilk
  // anlık görüntü alınamadıysa) kaçırılan olaylar için görüntü yeniden alınır.
  useEffect(() => {
    let wasLive = false;
    let hadDisconnect = false;
    api.loadSnapshot();
    return dataSource.connect(
      (message) => store.dispatch({ type: "event", message }),
      (status) => {
        store.dispatch({ type: "connection", status });
        if (status === "live") {
          if (hadDisconnect || !api.isSnapshotOk()) api.loadSnapshot();
          wasLive = true;
          hadDisconnect = false;
        } else if (wasLive) {
          hadDisconnect = true;
        }
      },
    );
  }, [api, store]);

  // Sistem sağlığı yoklaması; sekme görünmezken durur, görünür olunca hemen yenilenir.
  useEffect(() => {
    let cancelled = false;
    const poll = () => {
      if (document.visibilityState === "hidden") return;
      dataSource
        .getHealth()
        .then((health) => !cancelled && store.dispatch({ type: "health", health }))
        .catch((error) => !cancelled && store.dispatch({ type: "healthError", error: error.message }));
    };
    poll();
    const timer = setInterval(poll, HEALTH_POLL_MS);
    document.addEventListener("visibilitychange", poll);
    return () => {
      cancelled = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [store]);

  return <StoreContext.Provider value={api}>{children}</StoreContext.Provider>;
}

function useStoreApi() {
  const api = useContext(StoreContext);
  if (!api) throw new Error("AEGIS store'u yalnızca AegisProvider içinde kullanılabilir.");
  return api;
}

/**
 * Durumun bir parçasına abone olur. Seçici, her çağrıda yeni nesne üretmemeli
 * (ilkel değer veya durumdaki mevcut nesneyi döndürmeli).
 */
export function useAegisSelector(selector) {
  const { store } = useStoreApi();
  return useSyncExternalStore(store.subscribe, () => selector(store.getState()));
}

export function useAegisActions() {
  return useStoreApi().actions;
}

/** En yeni önce olay listesi (bellekteki son 500 olay) */
export function useIncidentList() {
  const order = useAegisSelector((s) => s.order);
  const incidentsById = useAegisSelector((s) => s.incidentsById);
  return useMemo(() => order.map((id) => incidentsById[id]), [order, incidentsById]);
}
