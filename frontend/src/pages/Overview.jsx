import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Activity, CircleAlert, Gauge, Radar, Bot, Siren } from "lucide-react";
import { useAegisActions, useAegisSelector, useIncidentList } from "../store/AegisProvider";
import { useAlertDrawer } from "../hooks/useAlertDrawer";
import { useAssetStatus, ASSET_WINDOW_MINUTES } from "../hooks/useAssetStatus";
import { FAMILY, FAMILY_ORDER, SEVERITY, SEVERITY_ORDER, STATUS_COLOR } from "../config/theme";
import { formatNumber, formatPercent } from "../utils/format";
import Card from "../components/ui/Card";
import StatTile from "../components/charts/StatTile";
import TrafficTimeline from "../components/charts/TrafficTimeline";
import BarList from "../components/charts/BarList";
import AlertStream from "../components/alerts/AlertStream";
import AssetStrip from "../components/port/AssetStrip";
import { EmptyState, ErrorState, Skeleton } from "../components/ui/States";

const STREAM_SIZE = 14;

export default function Overview() {
  const actions = useAegisActions();
  const stats = useAegisSelector((s) => s.stats);
  const initialLoad = useAegisSelector((s) => s.initialLoad);
  const loadError = useAegisSelector((s) => s.loadError);
  const alerts = useIncidentList();
  const assets = useAssetStatus();
  const { open } = useAlertDrawer();
  const loading = !stats;

  const traffic = stats?.traffic;
  const incidents = stats?.incidents;
  const sparks = useMemo(() => {
    const tail = traffic?.timeline?.slice(-20) ?? [];
    return {
      total: tail.map((b) => ({ v: b.normal + b.attack })),
      attack: tail.map((b) => ({ v: b.attack })),
    };
  }, [traffic?.timeline]);

  if (initialLoad === "error" && !stats) {
    return <ErrorState title="Backend'e ulaşılamadı" detail={loadError} onRetry={actions.retry} />;
  }

  const familyItems = FAMILY_ORDER.map((key) => ({
    key,
    label: `${FAMILY[key].label} · ${FAMILY[key].description}`,
    value: incidents?.by_family?.[key] ?? 0,
    color: FAMILY[key].color,
  }));
  const severityItems = SEVERITY_ORDER.map((key) => ({
    key,
    label: SEVERITY[key].label,
    value: incidents?.by_severity?.[key] ?? 0,
    color: SEVERITY[key].color,
    icon: CircleAlert,
  }));
  const reports = incidents?.reports ?? {};
  const accuracy = traffic?.live_accuracy;
  const packets = traffic?.packets;

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Analiz edilen paket" icon={Activity} loading={loading} value={formatNumber(packets?.total)}
          hint={`${formatNumber(packets?.normal)} normal`} spark={sparks.total} sparkColor={STATUS_COLOR.normal} />
        <StatTile label="Saldırı tahmini" icon={Radar} loading={loading} value={formatNumber(packets?.attack)}
          hint={packets?.total ? `Paketlerin ${formatPercent(packets.attack / packets.total)}'i` : "—"}
          spark={sparks.attack} sparkColor={STATUS_COLOR.attack} />
        <StatTile label="Olay" icon={Siren} loading={loading} value={formatNumber(incidents?.total)}
          hint={`${formatNumber(incidents?.open ?? 0)} açık · paketlerden gruplanmış`} />
        <StatTile label="Kritik olay" icon={CircleAlert} accent={SEVERITY.critical.color} loading={loading}
          value={formatNumber(incidents?.by_severity?.critical ?? 0)} hint="Aile + varlık kritikliğine göre" />
        <StatTile label="Llama 3 raporları" icon={Bot} loading={loading} value={formatNumber(reports.ready ?? 0)}
          hint={`${reports.pending ?? 0} kuyrukta · ${reports.processing ?? 0} hazırlanıyor · ${reports.failed ?? 0} hata`} />
        <StatTile label="Canlı aile doğruluğu" icon={Gauge} loading={loading} value={formatPercent(accuracy?.family, 1)}
          hint={accuracy?.evaluated ? `Yanlış alarm ${formatPercent(accuracy.false_alarm_rate, 1)} · veri seti etiketine göre` : "—"} />
      </div>

      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="grid min-w-0 gap-3">
          <Card title="Trafik zaman çizelgesi" subtitle="Son 60 dakika · tamamlanmış dakikalar · dakika başına paket" bodyClassName="p-3">
            <div className="h-56">
              {loading ? <Skeleton className="h-full" /> : <TrafficTimeline timeline={traffic.timeline} />}
            </div>
          </Card>
          <div className="grid gap-3 md:grid-cols-2">
            <Card title="Olay ailesi" subtitle="Olaydaki paketlerin çoğunluk oyu">
              {loading ? <Skeleton className="h-28" /> : incidents?.total ? <BarList items={familyItems} /> : <EmptyState title="Olay yok" />}
            </Card>
            <Card title="Olay önem seviyesi">
              {loading ? <Skeleton className="h-28" /> : incidents?.total ? <BarList items={severityItems} /> : <EmptyState title="Olay yok" />}
            </Card>
          </div>
        </div>

        <Card
          title="Canlı olay akışı"
          subtitle="En yeni olaylar"
          bodyClassName="p-0 max-h-[30rem] overflow-y-auto"
          actions={<Link to="/olaylar" className="text-[11px] text-accent hover:underline">Tümü →</Link>}
        >
          {initialLoad === "loading" && !alerts.length ? (
            <div className="space-y-2 p-4">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-8" />)}</div>
          ) : (
            <AlertStream incidents={alerts.slice(0, STREAM_SIZE)} onOpen={open} />
          )}
        </Card>
      </div>

      <Card
        title="Liman varlık durumu"
        subtitle={`Açık olaylar ve son ${ASSET_WINDOW_MINUTES} dakikadaki en yüksek önem seviyesi`}
        actions={<Link to="/varliklar" className="text-[11px] text-accent hover:underline">Harita →</Link>}
      >
        <AssetStrip assets={assets} />
      </Card>
    </div>
  );
}
