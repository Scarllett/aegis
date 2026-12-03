/** Recharts için ortak, koyu temalı tooltip. Metin rengi her zaman metin tonudur. */
export default function ChartTooltip({ active, payload, label, labelFormatter, valueFormatter = (v) => v }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-line-strong bg-surface-2 px-3 py-2 text-[12px] shadow-lg shadow-black/40">
      {label != null && <p className="mb-1 font-mono text-[11px] text-muted">{labelFormatter ? labelFormatter(label) : label}</p>}
      <ul className="space-y-0.5">
        {payload.map((item) => (
          <li key={item.dataKey ?? item.name} className="flex items-center gap-2">
            <span className="size-2 rounded-full" style={{ backgroundColor: item.color ?? item.payload?.fill }} aria-hidden />
            <span className="text-ink-2">{item.name}</span>
            <span className="ml-auto pl-3 font-mono text-ink tabular">{valueFormatter(item.value, item)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
