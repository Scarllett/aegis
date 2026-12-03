import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useIncidentList } from "../store/AegisProvider";
import { useAlertDrawer } from "../hooks/useAlertDrawer";
import { useAssetStatus, ASSET_WINDOW_MINUTES } from "../hooks/useAssetStatus";
import { ASSET_BY_ID, PORT_NAME, endpointsForAsset, resolveAssetId } from "../config/portAssets";
import { SEVERITY, STATUS_COLOR } from "../config/theme";
import { formatNumber, timeAgo } from "../utils/format";
import Card from "../components/ui/Card";
import PortMap from "../components/port/PortMap";
import AlertStream from "../components/alerts/AlertStream";
import { EmptyState } from "../components/ui/States";

export default function Assets() {
  const assets = useAssetStatus();
  const alerts = useIncidentList();
  const { open } = useAlertDrawer();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("varlik");
  const selected = selectedId ? ASSET_BY_ID[selectedId] : null;
  const selectedEntry = assets.find((a) => a.asset.id === selectedId);

  const select = (id) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (next.get("varlik") === id) next.delete("varlik");
      else next.set("varlik", id);
      return next;
    });

  const assetAlerts = useMemo(
    () => (selectedId ? alerts.filter((a) => resolveAssetId(a) === selectedId).slice(0, 30) : []),
    [alerts, selectedId],
  );

  return (
    <div className="grid gap-3 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <Card
        title={`${PORT_NAME} · şematik harita`}
        subtitle={`Kurgusal liman planı · renkler açık olaylar ve son ${ASSET_WINDOW_MINUTES} dk içindeki en yüksek önem seviyesi`}
        bodyClassName="p-2"
      >
        <PortMap assets={assets} selectedId={selectedId} onSelect={select} />
        <ul className="flex flex-wrap gap-x-4 gap-y-1 px-2 pb-1 text-[11px] text-ink-2" aria-label="Renk açıklaması">
          <li className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: STATUS_COLOR.ok }} />Normal</li>
          {["critical", "high", "medium"].map((s) => (
            <li key={s} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: SEVERITY[s].color }} />{SEVERITY[s].label}</li>
          ))}
        </ul>
      </Card>

      <div className="grid min-w-0 content-start gap-3">
        {selected ? (
          <>
            <Card title="Seçili varlık" actions={<button type="button" onClick={() => select(selected.id)} className="text-[11px] text-ink-2 hover:text-ink">Seçimi kaldır</button>}>
              <p className="text-[15px] font-semibold text-ink">{selected.name}</p>
              <p className="text-[12px] text-muted">{selected.zone}</p>
              <p className="mt-2 text-[13px] text-ink-2">{selected.description}</p>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-[12px]">
                <div>
                  <dt className="text-[10px] uppercase text-muted">Kritiklik</dt>
                  <dd style={{ color: SEVERITY[selected.criticality].color }}>{SEVERITY[selected.criticality].label}</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase text-muted">Son {ASSET_WINDOW_MINUTES} dk</dt>
                  <dd className="font-mono text-ink tabular">{formatNumber(selectedEntry?.recent)} olay</dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase text-muted">Son olay</dt>
                  <dd className="text-ink">{timeAgo(selectedEntry?.last?.opened_at_iso)}</dd>
                </div>
              </dl>
              <div className="mt-3 text-[11px] text-muted">
                Test ortamı adresleri:
                {endpointsForAsset(selected.id).length ? (
                  <ul className="mt-1 space-y-0.5">
                    {endpointsForAsset(selected.id).map((r) => (
                      <li key={`${r.ip}-${r.ports}`} className="font-mono text-ink-2">
                        {r.ip === "network" ? "IP'siz trafik" : r.ip}{r.ports !== "*" && `:${r.ports.join(",")}`}
                        <span className="ml-1.5 font-sans text-muted">· {r.role}</span>
                      </li>
                    ))}
                  </ul>
                ) : <span className="ml-1">eşlenmemiş (bu varlığa yönelik trafik test ortamında yok)</span>}
              </div>
            </Card>
            <Card
              title="Bu varlığa yönelik olaylar"
              bodyClassName="p-0 max-h-[26rem] overflow-y-auto"
              actions={<Link to={`/olaylar?varlik=${selected.id}`} className="text-[11px] text-accent hover:underline">Tümü →</Link>}
            >
              <AlertStream incidents={assetAlerts} onOpen={open} emptyHint="Bu varlığa yönelik olay yok." />
            </Card>
          </>
        ) : (
          <Card title="Varlıklar" bodyClassName="p-0">
            <ul className="divide-y divide-line">
              {assets.map(({ asset, status, recent, total }) => (
                <li key={asset.id}>
                  <button type="button" onClick={() => select(asset.id)} className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-surface-2">
                    <span className="size-2.5 shrink-0 rounded-full" style={{ background: status === "ok" ? STATUS_COLOR.ok : SEVERITY[status].color }} aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[13px] text-ink">{asset.name}</span>
                      <span className="block text-[11px] text-muted">{asset.zone} · kritiklik {SEVERITY[asset.criticality].label.toLowerCase()}</span>
                    </span>
                    <span className="text-right font-mono text-[12px] text-ink-2 tabular">
                      {recent}<span className="text-muted"> / {total}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <p className="border-t border-line px-4 py-2 text-[11px] text-muted">Sayılar: son {ASSET_WINDOW_MINUTES} dk / bellekteki toplam</p>
          </Card>
        )}
        {!selected && !alerts.length && <EmptyState title="Henüz olay yok" />}
      </div>
    </div>
  );
}
