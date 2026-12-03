import { memo } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ASSET_BY_ID, resolveAssetId } from "../../config/portAssets";
import { SEVERITY, peerLabel } from "../../config/theme";
import { formatNumber, formatTime } from "../../utils/format";
import { FamilyTag, IncidentStatusBadge, ReportStatusBadge, SeverityBadge } from "../ui/Badges";
import { EmptyState } from "../ui/States";

const StreamRow = memo(function StreamRow({ incident, onOpen }) {
  const asset = ASSET_BY_ID[resolveAssetId(incident)];
  const color = SEVERITY[incident.severity]?.color;
  return (
    <motion.li
      layout="position"
      initial={{ opacity: 0, y: -8, backgroundColor: `${color}26` }}
      animate={{ opacity: 1, y: 0, backgroundColor: "rgba(0,0,0,0)" }}
      transition={{ duration: 0.2, backgroundColor: { duration: 1.2 } }}
    >
      <button
        type="button"
        onClick={() => onOpen(incident.id)}
        className="grid w-full grid-cols-[auto_auto_1fr_auto] items-center gap-x-3 gap-y-1 px-4 py-2 text-left hover:bg-surface-2 sm:grid-cols-[4.5rem_6rem_7.5rem_1fr_4rem_4.5rem_auto]"
        style={{ boxShadow: `inset 2px 0 0 ${color}` }}
      >
        <time className="font-mono text-[11px] text-muted tabular">{formatTime(incident.opened_at_iso)}</time>
        <SeverityBadge severity={incident.severity} />
        <span className="hidden sm:block"><FamilyTag family={incident.family} /></span>
        <span className="min-w-0 truncate text-[13px] text-ink">
          <span className="sm:hidden"><FamilyTag family={incident.family} short /> </span>
          {asset?.short ?? "Eşlenmemiş"}
          <span className="ml-1.5 hidden font-mono text-[11px] text-muted md:inline">← {peerLabel(incident.peer)}</span>
        </span>
        <span className="hidden text-right font-mono text-[12px] text-ink-2 tabular sm:block" title="Paket sayısı">
          {formatNumber(incident.packets)}
        </span>
        <span className="hidden sm:block"><IncidentStatusBadge status={incident.status} /></span>
        <ReportStatusBadge status={incident.report?.status} withLabel={false} />
      </button>
    </motion.li>
  );
});

export default function AlertStream({ incidents, onOpen, emptyHint }) {
  if (!incidents.length) {
    return <EmptyState title="Henüz olay yok" hint={emptyHint ?? "Simülatör çalıştığında tespit edilen saldırı olayları burada akar."} />;
  }
  return (
    <ul className="divide-y divide-line" aria-label="Canlı olay akışı">
      <AnimatePresence initial={false}>
        {incidents.map((incident) => (
          <StreamRow key={incident.id} incident={incident} onOpen={onOpen} />
        ))}
      </AnimatePresence>
    </ul>
  );
}
