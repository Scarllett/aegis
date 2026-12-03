import { memo } from "react";
import { Line, LineChart, ResponsiveContainer } from "recharts";
import { Skeleton } from "../ui/States";

/** Tek bir başlık rakamı; isteğe bağlı mini eğilim çizgisi (sparkline). */
function StatTile({ label, value, hint, accent, icon: Icon, spark, sparkColor = "#7a8a99", loading }) {
  return (
    <div className="flex min-w-0 flex-col justify-between gap-2 rounded-lg border border-line bg-surface p-3" style={accent ? { boxShadow: `inset 0 2px 0 ${accent}` } : undefined}>
      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted">
        {Icon && <Icon size={12} style={accent ? { color: accent } : undefined} aria-hidden />}
        {label}
      </div>
      {loading ? (
        <Skeleton className="h-7 w-24" />
      ) : (
        <div className="flex items-end justify-between gap-2">
          <span className="font-mono text-2xl leading-none font-semibold text-ink tabular">{value}</span>
          {spark && spark.length > 1 && (
            <div className="h-7 w-20 shrink-0" aria-hidden>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={spark}>
                  <Line type="monotone" dataKey="v" stroke={sparkColor} strokeWidth={1.5} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}
      {hint && <p className="truncate text-[11px] text-muted">{hint}</p>}
    </div>
  );
}

export default memo(StatTile);
