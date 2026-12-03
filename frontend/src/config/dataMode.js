/**
 * Veri kaynağı modu.
 *   live : Gerçek AEGIS backend (varsayılan)   -> npm run dev
 *   mock : Tarayıcıda üretilen ÖRNEK VERİ      -> npm run dev:mock
 *
 * Ayarlar: frontend/.env (live) ve frontend/.env.mock (mock)
 */
export const DATA_MODE = import.meta.env.VITE_DATA_MODE === "mock" ? "mock" : "live";
export const IS_MOCK = DATA_MODE === "mock";

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
