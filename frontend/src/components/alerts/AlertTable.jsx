import { memo } from "react";
import { ArrowRight } from "lucide-react";
import { ASSET_BY_ID, resolveAssetId } from "../../config/portAssets";
import { ATTACK_TYPE, SEVERITY, peerLabel, targetLabel } from "../../config/theme";
import { formatDateTime, formatDuration, formatNumber, formatPercent } from "../../utils/format";
import { FamilyTag, IncidentStatusBadge, ReportStatusBadge, SeverityBadge } from "../ui/Badges";

/** Olay tablosu: her satır bir saldırı olayıdır (aynı saldırgan -> aynı varlık). */
const Row = memo(function Row({ incident, onOpen, selected }) {
  const asset = ASSET_BY_ID[resolveAssetId(incident)];
  const mainType = incident.types_ranked?.[0];
  return (
    <tr
      onClick={() => onOpen(incident.id)}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onOpen(incident.id))}
      tabIndex={0}
      aria-selected={selected}
      className={`cursor-pointer border-b border-line text-[13px] hover:bg-surface-2 focus:bg-surface-2 ${selected ? "bg-surface-3" : ""}`}
      style={{ boxShadow: `inset 2px 0 0 ${SEVERITY[incident.severity]?.color}` }}
    >
      <td className="px-3 py-2 font-mono text-[11px] whitespace-nowrap text-ink-2 tabular">{formatDateTime(incident.opened_at_iso)}</td>
      <td className="px-3 py-2"><SeverityBadge severity={incident.severity} /></td>
      <td className="px-3 py-2">
        <FamilyTag family={incident.family} />
        {mainType && <span className="ml-1.5 hidden text-[11px] text-muted xl:inline">{ATTACK_TYPE[mainType] ?? mainType}</span>}
      </td>
      <td className="max-w-48 truncate px-3 py-2 text-ink">{asset?.name ?? <span className="text-muted">Eşlenmemiş</span>}</td>
      <td className="hidden px-3 py-2 font-mono text-[12px] whitespace-nowrap text-ink-2 md:table-cell">
        {peerLabel(incident.peer)} <ArrowRight size={11} className="inline text-muted" aria-label="hedef" /> {targetLabel(incident.target)}
        {incident.target_port && <span className="text-muted">:{incident.target_port}</span>}
      </td>
      <td className="px-3 py-2 text-right font-mono text-[12px] text-ink tabular">{formatNumber(incident.packets)}</td>
      <td className="hidden px-3 py-2 text-right font-mono text-[12px] text-ink-2 tabular lg:table-cell">
        {formatDuration(incident.duration != null ? Math.round(incident.duration * 1000) : null)}
      </td>
      <td className="hidden px-3 py-2 text-right font-mono text-[12px] text-ink-2 tabular lg:table-cell">{formatPercent(incident.mean_confidence)}</td>
      <td className="px-3 py-2"><IncidentStatusBadge status={incident.status} /></td>
      <td className="px-3 py-2"><ReportStatusBadge status={incident.report?.status} /></td>
      <td className="hidden px-3 py-2 font-mono text-[11px] text-muted xl:table-cell">{incident.id}</td>
    </tr>
  );
});

export default function AlertTable({ incidents, onOpen, selectedId }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] border-collapse">
        <caption className="sr-only">Olay listesi</caption>
        <thead>
          <tr className="border-b border-line-strong text-left text-[10px] font-semibold uppercase tracking-wider text-muted">
            <th scope="col" className="px-3 py-2">Açılış</th>
            <th scope="col" className="px-3 py-2">Önem</th>
            <th scope="col" className="px-3 py-2">Aile</th>
            <th scope="col" className="px-3 py-2">Hedef varlık</th>
            <th scope="col" className="hidden px-3 py-2 md:table-cell">Kaynak → hedef</th>
            <th scope="col" className="px-3 py-2 text-right">Paket</th>
            <th scope="col" className="hidden px-3 py-2 text-right lg:table-cell">Süre</th>
            <th scope="col" className="hidden px-3 py-2 text-right lg:table-cell" title="Olaydaki paketlerin ortalama model güveni">Güven</th>
            <th scope="col" className="px-3 py-2">Durum</th>
            <th scope="col" className="px-3 py-2">Rapor</th>
            <th scope="col" className="hidden px-3 py-2 xl:table-cell">ID</th>
          </tr>
        </thead>
        <tbody>
          {incidents.map((incident) => (
            <Row key={incident.id} incident={incident} onOpen={onOpen} selected={incident.id === selectedId} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
