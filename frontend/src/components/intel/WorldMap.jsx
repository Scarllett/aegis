import { memo, useMemo, useState } from "react";
import { geoNaturalEarth1, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import worldTopology from "world-atlas/countries-110m.json";

const WIDTH = 900;
const HEIGHT = 440;

// Harita verisi pakete gömülüdür; internet bağlantısı gerektirmez.
const countries = feature(worldTopology, worldTopology.objects.countries);
const projection = geoNaturalEarth1().fitSize([WIDTH, HEIGHT], countries);
const pathFor = geoPath(projection);
const COUNTRY_PATHS = countries.features.map((f) => pathFor(f));

/** points: [{ id, lat, lng, color, label, sub }] */
function WorldMap({ points }) {
  const [hover, setHover] = useState(null);
  const projected = useMemo(
    () =>
      points
        .filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lng))
        .map((p) => {
          const [x, y] = projection([p.lng, p.lat]);
          return { ...p, x, y };
        }),
    [points],
  );

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-auto w-full" role="img" aria-label={`Dünya haritasında ${projected.length} vaka`}>
        <g fill="#161d24" stroke="#24313c" strokeWidth={0.5}>
          {COUNTRY_PATHS.map((d, i) => <path key={i} d={d} />)}
        </g>
        <g>
          {projected.map((p) => (
            <circle
              key={p.id}
              cx={p.x}
              cy={p.y}
              r={hover?.id === p.id ? 6 : 4}
              fill={p.color}
              fillOpacity={0.85}
              stroke="#11161b"
              strokeWidth={1.5}
              onMouseEnter={() => setHover(p)}
              onMouseLeave={() => setHover(null)}
              className="cursor-pointer"
            >
              <title>{`${p.label} — ${p.sub}`}</title>
            </circle>
          ))}
        </g>
      </svg>
      {hover && (
        <div
          className="pointer-events-none absolute z-10 max-w-64 -translate-x-1/2 -translate-y-full rounded-md border border-line-strong bg-surface-2 px-3 py-2 text-[12px] shadow-lg shadow-black/40"
          style={{ left: `${(hover.x / WIDTH) * 100}%`, top: `calc(${(hover.y / HEIGHT) * 100}% - 10px)` }}
        >
          <p className="text-ink">{hover.label}</p>
          <p className="text-[11px] text-muted">{hover.sub}</p>
        </div>
      )}
    </div>
  );
}

export default memo(WorldMap);
