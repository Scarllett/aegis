/** AEGIS backend v3 REST istemcisi (Axios). */

import axios from "axios";
import { API_BASE_URL } from "../config/dataMode";

const http = axios.create({ baseURL: API_BASE_URL, timeout: 8000 });

/** Tüm hataları kullanıcıya gösterilebilir tek bir biçime çevirir. */
function normalizeError(error) {
  if (error.response) {
    const { status, data } = error.response;
    const detail = typeof data?.detail === "string" ? data.detail : null;
    const message =
      status === 404 ? detail ?? "Kayıt bulunamadı."
      : status === 422 ? `Geçersiz istek: ${detail ?? "parametreleri kontrol edin"}`
      : `Backend hatası (HTTP ${status})${detail ? `: ${detail}` : ""}`;
    return Object.assign(new Error(message), { status });
  }
  if (error.code === "ECONNABORTED") {
    return Object.assign(new Error("Backend zamanında yanıt vermedi."), { status: 0 });
  }
  return Object.assign(
    new Error(`Backend'e ulaşılamıyor (${API_BASE_URL}). uvicorn çalışıyor mu?`),
    { status: 0 },
  );
}

const get = (url, params) =>
  http.get(url, { params }).then((response) => response.data, (error) => Promise.reject(normalizeError(error)));

export const api = {
  getStats: () => get("/api/stats"),
  listIncidents: (params) => get("/api/incidents", params),
  getIncident: (id) => get(`/api/incidents/${encodeURIComponent(id)}`),
  getHealth: () => get("/api/health"),
  getModelMetrics: () => get("/api/model/metrics"),
};
