/**
 * UI'ın konuştuğu TEK veri arayüzü. Bileşenler doğrudan mock'a ya da
 * HTTP/WebSocket'e erişmez; yalnızca bu dosyadaki fonksiyonları kullanır.
 *
 *   live : gerçek AEGIS backend v3 (api.js + socket.js)        -> npm run dev
 *   mock : KAYITLI GERÇEK OTURUMUN yeniden oynatılması          -> npm run dev:mock
 *          (services/mock/session.json; bkz. mock/mockBackend.js)
 *
 * Mock backend yalnızca mock modda yüklenir; canlı modda paketlenmez.
 */

import { API_BASE_URL, IS_MOCK } from "../config/dataMode";
import { api } from "./api";
import { createEventSocket } from "./socket";

const WS_URL = `${API_BASE_URL.replace(/^http/, "ws")}/ws/events`;

const liveSource = {
  ...api,
  /**
   * Canlı olay akışına abone olur.
   * onMessage({type, data, ts}) · onStatus("connecting"|"live"|"reconnecting"|"offline")
   */
  connect: (onMessage, onStatus) => createEventSocket({ url: WS_URL, onMessage, onStatus }),
};

function createMockSource() {
  const backendPromise = import("./mock/mockBackend").then((m) => m.mockBackend);
  const latency = (fn, ms = 180) =>
    backendPromise.then((backend) => new Promise((resolve) => setTimeout(() => resolve(fn(backend)), ms + Math.random() * 120)));

  return {
    getStats: () => latency((b) => b.getStats()),
    listIncidents: (params) => latency((b) => b.listIncidents(params)),
    getIncident: (id) =>
      latency((b) => b.getIncident(id)).then((record) => {
        if (!record) throw Object.assign(new Error("Olay bulunamadı."), { status: 404 });
        return record;
      }),
    getHealth: () => latency((b) => b.getHealth()),
    getModelMetrics: () => latency((b) => b.getModelMetrics()),
    connect(onMessage, onStatus) {
      onStatus("connecting");
      let unsubscribe = () => {};
      let cancelled = false;
      backendPromise.then((backend) =>
        setTimeout(() => {
          if (cancelled) return;
          onStatus("live");
          unsubscribe = backend.subscribe(onMessage);
        }, 400),
      );
      return () => {
        cancelled = true;
        unsubscribe();
      };
    },
  };
}

export const dataSource = IS_MOCK ? createMockSource() : liveSource;
