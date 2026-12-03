import { NavLink } from "react-router-dom";
import { Activity, Anchor, ChartColumn, Globe, LayoutDashboard, PanelLeftClose, PanelLeftOpen, Server, ShieldCheck, X } from "lucide-react";
import { useAegisSelector } from "../../store/AegisProvider";

export const NAV_ITEMS = [
  { to: "/", label: "Genel Bakış", icon: LayoutDashboard, end: true },
  { to: "/olaylar", label: "Olaylar", icon: Activity, badge: "critical" },
  { to: "/varliklar", label: "Liman Varlıkları", icon: Anchor },
  { to: "/istihbarat", label: "Tehdit İstihbaratı", icon: Globe },
  { to: "/model", label: "Model Performansı", icon: ChartColumn },
  { to: "/sistem", label: "Sistem Durumu", icon: Server },
];

function CriticalCount() {
  const count = useAegisSelector((s) => s.stats?.by_severity?.critical ?? 0);
  if (!count) return null;
  return (
    <span className="ml-auto rounded bg-critical/15 px-1.5 font-mono text-[10px] font-bold text-critical tabular" title={`${count} kritik alarm`}>
      {count > 999 ? "999+" : count}
    </span>
  );
}

export default function Sidebar({ collapsed, onToggle, mobileOpen, onMobileClose }) {
  const content = (
    <nav aria-label="Ana menü" className="flex h-full flex-col">
      <div className="flex h-14 items-center gap-2.5 border-b border-line px-4">
        <ShieldCheck size={22} className="shrink-0 text-ok" aria-hidden />
        {!collapsed && (
          <div className="leading-tight">
            <div className="text-sm font-bold tracking-[0.2em] text-ink">AEGIS</div>
            <div className="text-[10px] uppercase tracking-widest text-muted">Port SOC</div>
          </div>
        )}
        <button type="button" onClick={onMobileClose} className="ml-auto rounded p-1 text-muted hover:text-ink lg:hidden" aria-label="Menüyü kapat">
          <X size={18} />
        </button>
      </div>

      <ul className="flex-1 space-y-0.5 p-2">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end, badge }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={end}
              onClick={onMobileClose}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 text-[13px] transition-colors ${
                  isActive
                    ? "bg-surface-3 text-ink shadow-[inset_2px_0_0_var(--color-ok)]"
                    : "text-ink-2 hover:bg-surface-2 hover:text-ink"
                }`
              }
            >
              <Icon size={17} className="shrink-0" aria-hidden />
              {!collapsed && <span className="truncate">{label}</span>}
              {!collapsed && badge === "critical" && <CriticalCount />}
            </NavLink>
          </li>
        ))}
      </ul>

      <button
        type="button"
        onClick={onToggle}
        className="hidden items-center gap-2 border-t border-line px-4 py-3 text-xs text-muted hover:text-ink lg:flex"
        aria-label={collapsed ? "Menüyü genişlet" : "Menüyü daralt"}
      >
        {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        {!collapsed && "Daralt"}
      </button>
    </nav>
  );

  return (
    <>
      <aside className={`hidden shrink-0 border-r border-line bg-surface lg:block ${collapsed ? "w-16" : "w-56"}`}>{content}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button type="button" className="absolute inset-0 bg-black/60" onClick={onMobileClose} aria-label="Menüyü kapat" />
          <aside className="relative h-full w-64 border-r border-line bg-surface">{content}</aside>
        </div>
      )}
    </>
  );
}
