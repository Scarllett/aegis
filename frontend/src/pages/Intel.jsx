import { useDeferredValue, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Search } from "lucide-react";
import mcad from "../data/mcad.json";
import { CHART } from "../config/theme";
import { formatNumber, formatPercent } from "../utils/format";
import Card from "../components/ui/Card";
import StatTile from "../components/charts/StatTile";
import ChartTooltip from "../components/charts/ChartTooltip";
import BarList from "../components/charts/BarList";
import WorldMap from "../components/intel/WorldMap";
import { EmptyState } from "../components/ui/States";

/**
 * GERÇEK VERİ: MCAD (Maritime Cyber Attack Database) — kamuya açık
 * denizcilik siber olayları. Örnek veri değildir; mock modda da aynıdır.
 */

const GROUPS = [
  { key: "Ransomware", label: "Fidye yazılımı", color: "#3987e5" },
  { key: "Navigasyon (AIS/GPS)", label: "Navigasyon (AIS/GPS)", color: "#199e70" },
  { key: "Hacking", label: "Sızma (hacking)", color: "#9085e9" },
  { key: "DDoS", label: "DDoS", color: "#d55181" },
  { key: "Diğer", label: "Diğer", color: CHART.other },
];
const GROUP_META = Object.fromEntries(GROUPS.map((g) => [g.key, g]));
const isTurkey = (c) => /turk|türk/i.test(c ?? "");

function SourceNote() {
  return (
    <span className="rounded border border-ok/40 bg-ok/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-ok" title="Bu sayfadaki veriler gerçek, kamuya açık vakalardır">
      Gerçek veri · MCAD
    </span>
  );
}

export default function Intel() {
  const [group, setGroup] = useState("");
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);

  const byYear = useMemo(() => {
    const years = new Map();
    for (const c of mcad) {
      const row = years.get(c.year) ?? { year: c.year, ...Object.fromEntries(GROUPS.map((g) => [g.key, 0])) };
      row[c.group] += 1;
      years.set(c.year, row);
    }
    return [...years.values()].sort((a, b) => a.year - b.year);
  }, []);

  const groupCounts = useMemo(
    () => GROUPS.map((g) => ({ key: g.key, label: g.label, color: g.color, value: mcad.filter((c) => c.group === g.key).length })),
    [],
  );

  const topTypes = useMemo(() => {
    const counts = new Map();
    for (const c of mcad) {
      const key = c.type.replace(/s$/i, "").replace(/company/i, "Company").trim();
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6);
  }, []);

  const filtered = useMemo(() => {
    const q = deferredQuery.trim().toLowerCase();
    return mcad
      .filter((c) => (!group || c.group === group) && (!q || `${c.title} ${c.country} ${c.method} ${c.type}`.toLowerCase().includes(q)))
      .sort((a, b) => b.year - a.year);
  }, [group, deferredQuery]);

  const points = useMemo(
    () =>
      filtered.map((c, i) => ({
        id: `${i}-${c.title}`,
        lat: c.lat,
        lng: c.lng,
        color: GROUP_META[c.group].color,
        label: c.title,
        sub: `${c.year} · ${c.method} · ${c.country}`,
      })),
    [filtered],
  );

  const turkey = mcad.filter((c) => isTurkey(c.country));
  const years = byYear.map((r) => r.year);
  const ransomShare = groupCounts[0].value / mcad.length;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-2">
        <SourceNote />
        <span>Maritime Cyber Attack Database'den {formatNumber(mcad.length)} vaka · {years[0]}–{years[years.length - 1]}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Toplam vaka" value={formatNumber(mcad.length)} hint="Gemi, liman, nakliye ve lojistik" />
        <StatTile label="Fidye yazılımı payı" value={formatPercent(ransomShare)} hint="En yaygın saldırı yöntemi" />
        <StatTile label="Navigasyon saldırıları" value={formatNumber(groupCounts[1].value)} hint="AIS/GPS spoofing, jamming, going dark" />
        <StatTile label="Türkiye" value={formatNumber(turkey.length)} hint={turkey.length ? "Mağdur ülkesi Türkiye olan vakalar" : "—"} />
      </div>

      <div className="grid gap-3 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card title="Vaka haritası" subtitle={`${formatNumber(points.length)} vaka gösteriliyor${group ? ` · ${GROUP_META[group].label}` : ""}`} bodyClassName="p-2">
          <WorldMap points={points} />
          <ul className="flex flex-wrap gap-x-4 gap-y-1 px-2 pb-1 text-[11px] text-ink-2" aria-label="Renk açıklaması">
            {GROUPS.map((g) => (
              <li key={g.key} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: g.color }} />{g.label}</li>
            ))}
          </ul>
        </Card>
        <div className="grid min-w-0 content-start gap-3">
          <Card title="Saldırı yöntemi" subtitle="Tıklayarak filtreleyin">
            <BarList items={groupCounts} onSelect={(key) => setGroup((g) => (g === key ? "" : key))} />
          </Card>
          <Card title="En çok hedef alınanlar">
            <ul className="space-y-1.5 text-[12px]">
              {topTypes.map(([type, count]) => (
                <li key={type} className="flex justify-between gap-2">
                  <span className="truncate text-ink">{type}</span>
                  <span className="font-mono text-ink-2 tabular">{count}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <Card title="Yıllara göre vakalar" subtitle="Saldırı yöntemine göre yığılmış" bodyClassName="p-3">
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-2" aria-label="Seriler">
          {GROUPS.map((g) => (
            <li key={g.key} className="flex items-center gap-1.5"><span className="size-2 rounded-sm" style={{ background: g.color }} />{g.label}</li>
          ))}
        </ul>
        <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={byYear} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid stroke={CHART.grid} vertical={false} />
            <XAxis dataKey="year" stroke={CHART.axis} tick={{ fontSize: 10 }} tickLine={false} axisLine={{ stroke: CHART.grid }} />
            <YAxis stroke={CHART.axis} tick={{ fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} width={44} />
            <Tooltip content={<ChartTooltip />} cursor={{ fill: "#ffffff08" }} />
            {GROUPS.map((g, i) => (
              <Bar key={g.key} dataKey={g.key} name={g.label} stackId="y" fill={g.color} stroke={CHART.surface} strokeWidth={2}
                radius={i === GROUPS.length - 1 ? [4, 4, 0, 0] : 0} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
        </div>
      </Card>

      <Card
        title="Vaka listesi"
        subtitle={`${formatNumber(filtered.length)} vaka`}
        bodyClassName="p-0"
        actions={
          <span className="relative">
            <Search size={13} className="absolute top-1/2 left-2 -translate-y-1/2 text-muted" aria-hidden />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Vaka, ülke, yöntem…"
              aria-label="Vakalarda ara"
              maxLength={100}
              className="w-44 rounded border border-line-strong bg-surface-2 py-1 pr-2 pl-6 text-[12px] text-ink placeholder:text-muted sm:w-60"
            />
          </span>
        }
      >
        {filtered.length ? (
          <div className="max-h-96 overflow-auto">
            <table className="w-full min-w-[600px] text-[12px]">
              <thead className="sticky top-0 bg-surface">
                <tr className="border-b border-line-strong text-left text-[10px] font-semibold uppercase tracking-wider text-muted">
                  <th scope="col" className="px-3 py-2">Yıl</th>
                  <th scope="col" className="px-3 py-2">Vaka</th>
                  <th scope="col" className="px-3 py-2">Yöntem</th>
                  <th scope="col" className="px-3 py-2">Hedef tipi</th>
                  <th scope="col" className="px-3 py-2">Ülke</th>
                </tr>
              </thead>
              <tbody>
                {filtered.slice(0, 200).map((c, i) => (
                  <tr key={`${i}-${c.title}`} className="border-b border-line hover:bg-surface-2">
                    <td className="px-3 py-1.5 font-mono text-ink-2 tabular">{c.year}</td>
                    <td className="px-3 py-1.5 text-ink">{c.title}</td>
                    <td className="px-3 py-1.5 whitespace-nowrap text-ink-2">
                      <span className="mr-1.5 inline-block size-2 rounded-full" style={{ background: GROUP_META[c.group].color }} aria-hidden />
                      {c.method}
                    </td>
                    <td className="px-3 py-1.5 text-ink-2">{c.type}</td>
                    <td className="px-3 py-1.5 text-ink-2">{c.country}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {filtered.length > 200 && <p className="px-3 py-2 text-[11px] text-muted">İlk 200 vaka gösteriliyor; aramayı daraltın.</p>}
          </div>
        ) : (
          <EmptyState title="Aramaya uyan vaka yok" />
        )}
      </Card>
    </div>
  );
}
