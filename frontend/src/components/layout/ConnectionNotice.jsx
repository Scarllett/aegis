import { WifiOff } from "lucide-react";
import { useAegisSelector } from "../../store/AegisProvider";
import { API_BASE_URL, IS_MOCK } from "../../config/dataMode";
import { formatTime } from "../../utils/format";

/**
 * Canlı modda bağlantı koptuğunda gösterilir. Ekran kilitlenmez; son veriler
 * yerinde kalır ve istemci arka planda yeniden bağlanmayı dener.
 */
export default function ConnectionNotice() {
  const connection = useAegisSelector((s) => s.connection);
  const lastEventAt = useAegisSelector((s) => s.lastEventAt);
  const initialLoad = useAegisSelector((s) => s.initialLoad);
  if (IS_MOCK) return null;

  const neverConnected = !lastEventAt && initialLoad !== "ready";
  if (connection === "live" || (connection === "connecting" && !neverConnected)) return null;
  if (connection === "connecting" && initialLoad === "loading") return null;

  const reconnecting = connection === "reconnecting";
  return (
    <div role="status" className={`flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-4 py-2 text-[12px] ${reconnecting ? "border-medium/40 bg-medium/10" : "border-critical/40 bg-critical/10"}`}>
      <WifiOff size={15} className={reconnecting ? "text-medium" : "text-critical"} aria-hidden />
      <span className="font-semibold text-ink">
        {reconnecting ? "Canlı bağlantı koptu, yeniden bağlanılıyor…" : "AEGIS backend'ine ulaşılamıyor."}
      </span>
      <span className="text-ink-2">
        {lastEventAt ? `Son güncelleme ${formatTime(lastEventAt)}; ekrandaki veriler o ana ait.` : "Henüz veri alınamadı."}
      </span>
      {!reconnecting && (
        <span className="text-muted">
          Backend'i başlatın: <code className="rounded bg-surface-2 px-1 font-mono text-ink-2">cd backend && python -m uvicorn aegis_api.main:app --port 8000</code>
          <span className="ml-2 font-mono">({API_BASE_URL})</span> · Arka planda denemeye devam ediliyor.
        </span>
      )}
    </div>
  );
}
