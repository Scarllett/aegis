import { memo, useMemo } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CHART, STATUS_COLOR } from "../../config/theme";
import { formatMinute, formatNumber } from "../../utils/format";
import ChartTooltip from "./ChartTooltip";

const SERIES = [
  { key: "normal", name: "Normal trafik", color: STATUS_COLOR.normal },
  { key: "attack", name: "Saldırı", color: STATUS_COLOR.attack },
];

/**
 * Son 60 dakikada dakika başına analiz edilen trafik (Normal / Saldırı).
 * İçinde bulunulan dakika henüz dolmadığı için gösterilmez; aksi hâlde çizgi
 * sonda sıfıra düşer ve trafik durmuş gibi görünür.
 */
function TrafficTimeline({ timeline }) {
  const completed = useMemo(() => timeline.slice(0, -1), [timeline]);
  return (
    <div className="flex h-full flex-col">
      <ul className="mb-2 flex gap-4 text-[11px] text-ink-2" aria-label="Seriler">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span className="h-0.5 w-4 rounded" style={{ backgroundColor: s.color }} aria-hidden />
            {s.name}
          </li>
        ))}
      </ul>
      <div className="min-h-0 flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={completed} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid stroke={CHART.grid} vertical={false} />
            <XAxis
              dataKey="minute"
              tickFormatter={formatMinute}
              stroke={CHART.axis}
              tick={{ fontSize: 10 }}
              tickLine={false}
              axisLine={{ stroke: CHART.grid }}
              minTickGap={40}
            />
            <YAxis stroke={CHART.axis} tick={{ fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} width={44} />
            <Tooltip
              content={<ChartTooltip labelFormatter={formatMinute} valueFormatter={formatNumber} />}
              cursor={{ stroke: CHART.axis, strokeDasharray: "3 3" }}
            />
            {SERIES.map((s) => (
              <Line
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.name}
                stroke={s.color}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, stroke: CHART.surface, strokeWidth: 2 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default memo(TrafficTimeline);
