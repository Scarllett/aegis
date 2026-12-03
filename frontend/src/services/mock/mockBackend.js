/**
 * ÖRNEK VERİ MODU (npm run dev:mock): KAYITLI GERÇEK OTURUMUN yeniden oynatılması.
 *
 * session.json, gerçek sistemden kaydedildi (backend v3 + simülatör + yerel Llama 3;
 * kaydedici: backend/tools/record_session.py). Olaylar, raporlar ve istatistikler uydurma
 * değildir; yalnızca zamanları "şimdi"ye kaydırılır ve kayıttaki hızla yeniden oynatılır.
 * Oturum bitince baştan başlar (panel bunu backend yeniden başlaması gibi görür ve sıfırlanır).
 *
 * Arayüz, canlı veri kaynağıyla aynıdır: getStats, listIncidents, getIncident, getHealth,
 * getModelMetrics, subscribe(onMessage).
 */

import session from "./session.json";

const ISO_KEYS = new Set(["opened_at_iso", "last_seen_iso", "closed_at_iso", "started_at", "minute", "server_time", "ts"]);
const EPOCH_KEYS = new Set(["opened_at", "last_seen", "closed_at", "t"]);
const recordedStart = Date.parse(session.events.find((e) => e.type === "hello")?.ts ?? session.events[0].ts);
const duration = (session.duration_seconds + 5) * 1000;
const START_KEY = "aegis-mock-replay-start";

/** Kayıttaki zamanları oynatma başlangıcına göre kaydırır (derin kopya). */
function shift(value, offsetMs, key = "") {
  if (Array.isArray(value)) return value.map((v) => shift(v, offsetMs));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, shift(v, offsetMs, k)]));
  }
  if (typeof value === "string" && ISO_KEYS.has(key)) {
    const t = Date.parse(value);
    return Number.isNaN(t) ? value : new Date(t + offsetMs).toISOString();
  }
  if (typeof value === "number" && EPOCH_KEYS.has(key) && value > 1e9) return value + offsetMs / 1000;
  return value;
}

function createReplay() {
  const listeners = new Set();
  let state;

  function reset(resume = false) {
    // Sayfa yenilenince oynatma baştan başlamasın: başlangıç anı sekmede saklanır
    const saved = Number(sessionStorage.getItem(START_KEY));
    const startedAt = resume && saved && Date.now() - saved < duration ? saved : Date.now();
    sessionStorage.setItem(START_KEY, String(startedAt));
    state = { startedAt, offset: startedAt - recordedStart, cursor: 0, incidents: new Map(), stats: null };
    const hello = session.events.find((e) => e.type === "hello");
    state.stats = shift(hello.data.stats, state.offset);
  }

  function apply(event) {
    const e = shift(event, state.offset);
    if (e.type === "hello") return null;
    if (e.type === "stats.updated") state.stats = e.data;
    if (e.type.startsWith("incident.") || e.type === "report.updated") {
      const prev = state.incidents.get(e.data.id);
      state.incidents.set(e.data.id, prev ? { ...prev, ...e.data, report: { ...prev.report, ...e.data.report } } : e.data);
    }
    return { type: e.type, data: e.data, ts: new Date().toISOString() };
  }

  function tick() {
    const elapsed = Date.now() - state.startedAt;
    if (elapsed > duration) {
      reset();
      const hello = { type: "hello", data: { version: "kayıt", stats: state.stats }, ts: new Date().toISOString() };
      listeners.forEach((l) => l(hello));
      return;
    }
    while (state.cursor < session.events.length && session.events[state.cursor].t * 1000 <= elapsed) {
      const message = apply(session.events[state.cursor]);
      state.cursor += 1;
      if (message) listeners.forEach((l) => l(message));
    }
  }

  reset(true);
  // Kaldığı yere kadar olan olaylar sessizce uygulanır (abone yok), sonra canlı oynatma sürer
  tick();
  setInterval(tick, 250);

  const incidentList = () => [...state.incidents.values()].sort((a, b) => b.opened_at_iso.localeCompare(a.opened_at_iso));

  return {
    getStats: () => state.stats,
    listIncidents({ limit = 50, offset = 0, family, severity, asset, status } = {}) {
      const items = incidentList().filter((i) => (!family || i.family === family) && (!severity || i.severity === severity)
        && (!asset || i.asset?.id === asset) && (!status || i.status === status));
      return { total: items.length, items: items.slice(offset, offset + limit) };
    },
    getIncident(id) {
      const current = state.incidents.get(id);
      if (!current) return null;
      const full = shift(session.incidents[id] ?? {}, state.offset);
      // Oynatmada henüz hazır olmayan raporu erken göstermemek için güncel rapor durumu korunur
      const report = current.report?.status === "ready" ? { ...full.report, ...current.report } : current.report;
      return { ...full, ...current, samples: full.samples ?? current.samples, report };
    },
    getHealth: () => ({ ...session.health, server_time: new Date().toISOString(),
      uptime_seconds: Math.round((Date.now() - state.startedAt) / 1000) }),
    getModelMetrics: () => session.model_metrics,
    subscribe(listener) {
      listeners.add(listener);
      listener({ type: "hello", data: { version: "kayıt", stats: state.stats }, ts: new Date().toISOString() });
      return () => listeners.delete(listener);
    },
    info: { recordedAt: session.recorded_at, durationSeconds: session.duration_seconds },
  };
}

export const mockBackend = createReplay();
