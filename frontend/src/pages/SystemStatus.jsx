import { Bot, Cpu, Database, Radio, Server, Siren } from "lucide-react";
import { useAegisSelector } from "../store/AegisProvider";
import { API_BASE_URL, DATA_MODE } from "../config/dataMode";
import { formatDateTime, formatUptime, timeAgo } from "../utils/format";
import Card from "../components/ui/Card";
import { MockBadge, StatusDot } from "../components/ui/Badges";
import { ErrorState, Skeleton } from "../components/ui/States";

const STATUS_LABEL = { ok: "Çalışıyor", degraded: "Kısıtlı", down: "Çalışmıyor" };

const COMPONENTS = [
  { key: "api", name: "AEGIS API", icon: Server, describe: (c) => `Sürüm ${c.version}` },
  {
    key: "knowledge_base", name: "Bilgi tabanı (RAG)", icon: Database,
    describe: (c) => (c.source === "chromadb" ? `ChromaDB · ${c.collection ?? ""} · ${c.documents} belge` : `Yedek: tehditler.json${c.error ? ` · ${c.error}` : ""}`),
  },
  {
    key: "llm", name: "Llama 3 (Ollama)", icon: Bot,
    describe: (c) => (c.status === "ok" ? `Model: ${c.model}` : c.error ?? `Model: ${c.model}`),
  },
  { key: "report_worker", name: "Rapor kuyruğu", icon: Cpu, describe: (c) => `${c.queue_size} / ${c.queue_capacity} kuyrukta` },
  {
    key: "incident_engine", name: "Olay motoru", icon: Siren,
    describe: (c) => `${c.open} açık olay · kural: ${c.rule.min_packets} paket / ${c.rule.window} sn, güven ≥ ${c.rule.min_confidence}, `
      + `${c.rule.idle_close} sn sessizlikte kapanır · korunan: ${c.protected_ips.join(", ")}`,
  },
  { key: "websocket", name: "WebSocket", icon: Radio, describe: (c) => `${c.clients} bağlı istemci` },
];

export default function SystemStatus() {
  const health = useAegisSelector((s) => s.health);
  const healthError = useAegisSelector((s) => s.healthError);
  const lastEventAt = useAegisSelector((s) => s.lastEventAt);
  const connection = useAegisSelector((s) => s.connection);

  return (
    <div className="space-y-3">
      <Card title="Genel durum" actions={<MockBadge />}>
        {!health && !healthError ? (
          <Skeleton className="h-10" />
        ) : !health ? (
          <ErrorState title="Sağlık bilgisi alınamadı" detail={healthError} />
        ) : (
          <dl className="grid grid-cols-2 gap-4 text-[12px] md:grid-cols-4">
            <div>
              <dt className="text-[10px] uppercase text-muted">Durum</dt>
              <dd className="mt-1 flex items-center gap-2 text-[14px] text-ink">
                <StatusDot status={health.status} /> {STATUS_LABEL[health.status] ?? health.status}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase text-muted">Çalışma süresi</dt>
              <dd className="mt-1 font-mono text-[14px] text-ink tabular">{formatUptime(health.uptime_seconds)}</dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase text-muted">Son kontrol</dt>
              <dd className="mt-1 font-mono text-[14px] text-ink tabular">{formatDateTime(health.server_time)}</dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase text-muted">Son canlı olay</dt>
              <dd className="mt-1 text-[14px] text-ink">{timeAgo(lastEventAt)}</dd>
            </div>
          </dl>
        )}
        {healthError && health && (
          <p className="mt-3 text-[12px] text-medium">Son sağlık kontrolü başarısız: {healthError} (önceki sonuç gösteriliyor)</p>
        )}
      </Card>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {COMPONENTS.map(({ key, name, icon: Icon, describe }) => {
          const c = health?.components?.[key];
          return (
            <Card key={key} bodyClassName="p-4">
              <div className="flex items-start gap-3">
                <Icon size={20} className="mt-0.5 text-ink-2" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] font-semibold text-ink">{name}</p>
                  {c ? (
                    <>
                      <p className="mt-1 flex items-center gap-2 text-[12px] text-ink">
                        <StatusDot status={c.status} /> {STATUS_LABEL[c.status] ?? c.status}
                      </p>
                      <p className="mt-1 text-[12px] break-words text-muted">{describe(c)}</p>
                    </>
                  ) : (
                    <Skeleton className="mt-2 h-4 w-32" />
                  )}
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <Card title="Arayüz yapılandırması">
        <dl className="grid gap-3 text-[12px] sm:grid-cols-3">
          <div>
            <dt className="text-[10px] uppercase text-muted">Veri modu</dt>
            <dd className="mt-1 font-mono text-ink">{DATA_MODE === "mock" ? "mock (kayıtlı oturum oynatılıyor)" : "live (gerçek backend)"}</dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase text-muted">Backend adresi</dt>
            <dd className="mt-1 font-mono text-ink">{DATA_MODE === "mock" ? "— (kullanılmıyor)" : API_BASE_URL}</dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase text-muted">Bağlantı</dt>
            <dd className="mt-1 font-mono text-ink">{connection}</dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}
