import { memo, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Bell, Menu } from "lucide-react";
import { useAegisSelector } from "../../store/AegisProvider";
import { MockBadge, StatusDot } from "../ui/Badges";
import { PORT_NAME } from "../../config/portAssets";
import { NAV_ITEMS } from "./Sidebar";

const CONNECTION = {
  connecting: { label: "Bağlanıyor", status: "degraded", pulse: true },
  live: { label: "Canlı", status: "ok", pulse: true },
  reconnecting: { label: "Yeniden bağlanıyor", status: "degraded", pulse: true },
  offline: { label: "Bağlantı yok", status: "down", pulse: false },
};

/** Saniyede bir güncellenir; ayrı bileşen olduğu için yalnızca kendisi yeniden çizilir. */
const UtcClock = memo(function UtcClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <time className="hidden font-mono text-xs text-ink-2 tabular sm:block" dateTime={now.toISOString()}>
      {now.toISOString().slice(11, 19)} UTC
    </time>
  );
});

export default function Topbar({ onMenu }) {
  const connectionStatus = useAegisSelector((s) => s.connection);
  const critical = useAegisSelector((s) => s.stats?.by_severity?.critical ?? 0);
  const { pathname } = useLocation();
  const connection = CONNECTION[connectionStatus] ?? CONNECTION.offline;
  const page = NAV_ITEMS.find((item) => (item.end ? pathname === item.to : pathname.startsWith(item.to)));

  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-surface/80 px-4 backdrop-blur">
      <button type="button" onClick={onMenu} className="rounded p-1 text-ink-2 hover:text-ink lg:hidden" aria-label="Menüyü aç">
        <Menu size={20} />
      </button>
      <div className="min-w-0">
        <h1 className="truncate text-sm font-semibold text-ink">{page?.label ?? "AEGIS"}</h1>
        <p className="hidden truncate text-[11px] text-muted sm:block">{PORT_NAME} · Siber Olay İzleme</p>
      </div>

      <div className="ml-auto flex items-center gap-3">
        <MockBadge />
        <span
          className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-surface-2 px-2.5 py-1 text-[11px] text-ink"
          role="status"
          aria-live="polite"
        >
          <StatusDot status={connection.status} pulse={connection.pulse} />
          {connection.label}
        </span>
        <Link
          to="/olaylar?severity=critical"
          className="relative rounded p-1.5 text-ink-2 hover:bg-surface-2 hover:text-ink"
          aria-label={`Kritik alarmlar: ${critical}`}
        >
          <Bell size={18} />
          {critical > 0 && (
            <span className="absolute -top-0.5 -right-0.5 min-w-4 rounded-full bg-critical px-1 text-center font-mono text-[9px] font-bold leading-4 text-white tabular">
              {critical > 99 ? "99+" : critical}
            </span>
          )}
        </Link>
        <UtcClock />
      </div>
    </header>
  );
}
