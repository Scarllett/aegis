import { memo } from "react";
import { formatNumber, formatPercent } from "../../utils/format";

/**
 * Yatay çubuk listesi (az kategori için pastadan daha okunaklı).
 * Her çubukta etiket + değer + oran yazılıdır; renk tek başına bilgi taşımaz.
 * items: [{ key, label, value, color, icon? }]
 */
function BarList({ items, onSelect }) {
  const total = items.reduce((sum, item) => sum + item.value, 0);
  const max = Math.max(...items.map((item) => item.value), 1);
  return (
    <ul className="space-y-2.5">
      {items.map(({ key, label, value, color, icon: Icon, hint }) => {
        const Row = onSelect ? "button" : "div";
        return (
          <li key={key}>
            <Row
              {...(onSelect ? { type: "button", onClick: () => onSelect(key) } : {})}
              className={`group block w-full text-left ${onSelect ? "rounded hover:bg-surface-2" : ""}`}
              title={hint}
            >
              <div className="mb-1 flex items-center gap-1.5 text-[12px]">
                {Icon && <Icon size={12} style={{ color }} aria-hidden />}
                <span className="text-ink">{label}</span>
                <span className="ml-auto font-mono text-ink tabular">{formatNumber(value)}</span>
                <span className="w-10 text-right font-mono text-[11px] text-muted tabular">{formatPercent(total ? value / total : 0)}</span>
              </div>
              <div className="h-1.5 rounded-sm bg-surface-3" aria-hidden>
                <div className="h-full rounded-sm transition-[width] duration-500" style={{ width: `${(value / max) * 100}%`, backgroundColor: color }} />
              </div>
            </Row>
          </li>
        );
      })}
    </ul>
  );
}

export default memo(BarList);
