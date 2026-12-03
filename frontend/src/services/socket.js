/**
 * AEGIS canlı olay akışı (WS /ws/events) için dayanıklı WebSocket istemcisi.
 *
 * - Kopunca üstel geri çekilmeyle yeniden bağlanır (1 sn -> en fazla 30 sn, rastgele sapma ile).
 * - Sunucu 20 sn'de bir "ping" gönderir; 45 sn hiç mesaj gelmezse bağlantı ölü sayılır.
 * - Tarayıcı tekrar çevrimiçi olunca beklemeden yeniden dener.
 *
 * Durumlar: connecting -> live -> reconnecting -> (3 başarısız denemeden sonra) offline
 * "offline" iken de denemeye devam eder.
 */

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 30000;
const SILENCE_TIMEOUT_MS = 45000;
const OFFLINE_AFTER_ATTEMPTS = 3;

export function createEventSocket({
  url,
  onMessage,
  onStatus,
  silenceTimeoutMs = SILENCE_TIMEOUT_MS,
  baseDelayMs = BASE_DELAY_MS,
}) {
  let ws = null;
  let attempts = 0;
  let everConnected = false;
  let stopped = false;
  let retryTimer = null;
  let silenceTimer = null;

  const armSilenceTimer = () => {
    clearTimeout(silenceTimer);
    silenceTimer = setTimeout(() => ws?.close(4000, "heartbeat timeout"), silenceTimeoutMs);
  };

  const scheduleRetry = () => {
    if (stopped) return;
    attempts += 1;
    onStatus(attempts >= OFFLINE_AFTER_ATTEMPTS ? "offline" : everConnected ? "reconnecting" : "connecting");
    const delay = Math.min(MAX_DELAY_MS, baseDelayMs * 2 ** (attempts - 1));
    const jitter = delay * 0.2 * Math.random();
    clearTimeout(retryTimer);
    retryTimer = setTimeout(open, delay + jitter);
  };

  function open() {
    if (stopped) return;
    clearTimeout(retryTimer);
    if (!everConnected && attempts === 0) onStatus("connecting");

    try {
      ws = new WebSocket(url);
    } catch {
      scheduleRetry();
      return;
    }

    ws.onopen = () => {
      attempts = 0;
      everConnected = true;
      onStatus("live");
      armSilenceTimer();
    };

    ws.onmessage = (event) => {
      armSilenceTimer();
      let message;
      try {
        message = JSON.parse(event.data);
      } catch {
        return; // bozuk mesajı yok say
      }
      if (message?.type && message.type !== "ping" && message.type !== "pong") onMessage(message);
    };

    ws.onerror = () => ws?.close();

    ws.onclose = () => {
      clearTimeout(silenceTimer);
      ws = null;
      scheduleRetry();
    };
  }

  const onOnline = () => {
    if (!ws && !stopped) {
      attempts = 0;
      open();
    }
  };
  window.addEventListener("online", onOnline);

  open();

  return function close() {
    stopped = true;
    clearTimeout(retryTimer);
    clearTimeout(silenceTimer);
    window.removeEventListener("online", onOnline);
    if (ws) {
      ws.onclose = null;
      ws.close(1000, "client closed");
      ws = null;
    }
  };
}
