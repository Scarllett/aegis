export default function Card({ title, subtitle, actions, children, className = "", bodyClassName = "", as: Tag = "section" }) {
  return (
    <Tag className={`flex min-w-0 flex-col rounded-lg border border-line bg-surface ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <div className="min-w-0">
            {title && <h2 className="truncate text-[11px] font-semibold uppercase tracking-wider text-ink-2">{title}</h2>}
            {subtitle && <p className="truncate text-[11px] text-muted">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={`min-h-0 flex-1 ${bodyClassName || "p-4"}`}>{children}</div>
    </Tag>
  );
}
