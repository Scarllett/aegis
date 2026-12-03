import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Info } from "lucide-react";
import { dataSource } from "../services/dataSource";
import { ATTACK_TYPE, CHART, FAMILY } from "../config/theme";
import { formatDateTime, formatNumber, formatPercent } from "../utils/format";
import Card from "../components/ui/Card";
import StatTile from "../components/charts/StatTile";
import ChartTooltip from "../components/charts/ChartTooltip";
import { ErrorState, Skeleton } from "../components/ui/States";

const METRIC_SERIES = [
  { key: "precision", name: "Precision (kesinlik)", color: "#3987e5" },
  { key: "recall", name: "Recall (yakalama)", color: "#199e70" },
];

// Sıralı (sequential) tek renk tonu: düşük oran yüzeye yakın, yüksek oran parlak mavi
function cellColor(ratio) {
  const from = [22, 32, 44];
  const to = [57, 135, 229];
  const t = Math.sqrt(ratio);
  const rgb = from.map((f, i) => Math.round(f + (to[i] - f) * t));
  return `rgb(${rgb.join(",")})`;
}

const FAMILY_NAME = { normal: "Normal", ...Object.fromEntries(Object.entries(FAMILY).map(([k, v]) => [k, v.short])) };
const className = (c) => (c === "Normal" ? "Normal" : ATTACK_TYPE[c] ?? c);

function ConfusionMatrix({ classes, matrix }) {
  return (
    <div className="overflow-x-auto">
      <table className="mx-auto border-separate border-spacing-0.5 text-[12px]">
        <caption className="pb-2 text-left text-[11px] text-muted">Satır: gerçek sınıf · Sütun: model tahmini · hücre: satır içi oran (adet)</caption>
        <thead>
          <tr>
            <th scope="col" className="px-2 text-right text-[10px] font-normal text-muted">Gerçek ↓ / Tahmin →</th>
            {classes.map((c) => <th key={c} scope="col" className="px-2 py-1 font-mono font-semibold text-ink-2">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => {
            const total = row.reduce((a, b) => a + b, 0);
            return (
              <tr key={classes[i]}>
                <th scope="row" className="px-2 text-right font-mono font-semibold text-ink-2">{classes[i]}</th>
                {row.map((value, j) => {
                  const ratio = total ? value / total : 0;
                  return (
                    <td
                      key={j}
                      className="h-12 w-20 rounded text-center"
                      style={{ backgroundColor: cellColor(ratio), boxShadow: i === j ? "inset 0 0 0 2px #d7e0e7" : undefined }}
                      title={`Gerçek ${classes[i]} → tahmin ${classes[j]}: ${formatNumber(value)} (${formatPercent(ratio, 1)})`}
                    >
                      <span className={`block font-mono font-semibold tabular ${ratio > 0.45 ? "text-white" : "text-ink"}`}>{formatPercent(ratio)}</span>
                      <span className={`block font-mono text-[10px] tabular ${ratio > 0.45 ? "text-white/80" : "text-muted"}`}>{formatNumber(value)}</span>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function ModelPerformance() {
  const [state, setState] = useState({ data: null, error: null });

  const load = () => {
    setState({ data: null, error: null });
    dataSource.getModelMetrics().then(
      (data) => setState({ data, error: null }),
      (error) => setState({ data: null, error: error.message }),
    );
  };
  useEffect(load, []);

  if (state.error) return <ErrorState title="Model metrikleri alınamadı" detail={state.error} onRetry={load} />;
  const m = state.data;
  if (!m) {
    return (
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-24" />)}</div>
        <Skeleton className="h-72" />
      </div>
    );
  }

  const t = m.test_packet;
  const mixed = m.mixed_tuned?.test;
  const perClass = m.classes.map((c) => ({ name: className(c), key: c, ...t.per_class[c] }));
  const families = m.families.map((f) => FAMILY_NAME[f] ?? f);

  return (
    <div className="space-y-3">
      <p className="flex flex-wrap items-center gap-2 text-[12px] text-ink-2">
        <span className="rounded border border-ok/40 bg-ok/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-widest text-ok">Gerçek eğitim sonucu</span>
        XGBoost {m.version} · deney {m.experiment} · {m.dataset} · eşik t={m.threshold} · eğitim: {formatDateTime(m.trained_at)}
      </p>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Macro F1 (15 sınıf)" value={t.macro_f1.toLocaleString("tr-TR")} hint="Ayrı kayıtlar test kümesi (zaman bölmesi)" />
        <StatTile label="Karışık trafikte Macro F1" value={mixed ? mixed.macro_f1.toLocaleString("tr-TR") : "—"}
          hint="Saldırı ve normal trafik iç içe (test bölümünden)" />
        <StatTile label="Yanlış alarm" value={formatPercent(mixed?.false_alarm_rate ?? t.false_alarm_rate, 1)}
          hint={`Karışık test · ayrı kayıtlarda ${formatPercent(t.false_alarm_rate, 1)}`} />
        <StatTile label="Aile doğruluğu" value={formatPercent(t.family_accuracy, 1)}
          hint={`5 aile + Normal · karışıkta ${formatPercent(mixed?.family_accuracy, 1)}`} />
      </div>

      <div className="grid gap-3 xl:grid-cols-2">
        <Card title="Tür bazında precision ve recall" subtitle="Ayrı kayıtlar test kümesi" bodyClassName="p-3">
          <ul className="mb-2 flex gap-4 text-[11px] text-ink-2" aria-label="Seriler">
            {METRIC_SERIES.map((s) => (
              <li key={s.key} className="flex items-center gap-1.5"><span className="size-2 rounded-sm" style={{ background: s.color }} />{s.name}</li>
            ))}
          </ul>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={perClass} margin={{ top: 4, right: 8, bottom: 40, left: -16 }} barGap={1}>
                <CartesianGrid stroke={CHART.grid} vertical={false} />
                <XAxis dataKey="name" stroke={CHART.axis} tick={{ fontSize: 10 }} tickLine={false} axisLine={{ stroke: CHART.grid }}
                  interval={0} angle={-40} textAnchor="end" />
                <YAxis domain={[0, 1]} tickFormatter={(v) => `%${v * 100}`} stroke={CHART.axis} tick={{ fontSize: 10 }} tickLine={false} axisLine={false} width={48} />
                <Tooltip content={<ChartTooltip valueFormatter={(v) => formatPercent(v, 1)} />} cursor={{ fill: "#ffffff08" }} />
                {METRIC_SERIES.map((s) => (
                  <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="mt-3 w-full text-[12px]">
            <caption className="sr-only">Tür bazında metrikler</caption>
            <thead>
              <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-muted">
                <th scope="col" className="py-1">Tür</th><th scope="col" className="py-1 text-right">Precision</th>
                <th scope="col" className="py-1 text-right">Recall</th><th scope="col" className="py-1 text-right">F1</th>
                <th scope="col" className="py-1 text-right">Kayıt</th>
              </tr>
            </thead>
            <tbody className="font-mono tabular">
              {perClass.map((c) => (
                <tr key={c.key} className="border-b border-line/60">
                  <th scope="row" className="py-1 text-left font-sans font-semibold text-ink">{c.name}</th>
                  <td className="py-1 text-right text-ink-2">{formatPercent(c.precision, 1)}</td>
                  <td className="py-1 text-right text-ink-2">{formatPercent(c.recall, 1)}</td>
                  <td className="py-1 text-right text-ink-2">{c.f1.toLocaleString("tr-TR")}</td>
                  <td className="py-1 text-right text-ink-2">{formatNumber(c.support)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="Aile düzeyinde karışıklık matrisi" subtitle="Ayrı kayıtlar test kümesi" bodyClassName="p-3">
          <ConfusionMatrix classes={families} matrix={t.family_confusion_matrix} />
        </Card>
      </div>

      <Card title="Değerlendirme notu">
        <div className="flex gap-3 text-[13px] leading-relaxed text-ink-2">
          <Info size={16} className="mt-0.5 shrink-0 text-accent" aria-hidden />
          <div className="space-y-2">
            <p>
              Model, saldırı ve normal trafiğin <strong className="text-ink">iç içe aktığı karışık dizilerle</strong> de eğitildi: ayrı kayıtlarla
              eğitilen önceki model karışık trafikte normal paketlerin üçte birine alarm veriyordu. Eşik ve model seçimi karışık
              doğrulama kümesinde yapıldı; test sonuçları seçimde kullanılmadı.
            </p>
            <p>
              Bilinen zayıflıklar: <strong className="text-ink">Password</strong> en zayıf tür (recall {formatPercent(t.per_class.Password?.recall)});
              DDoS_UDP paketlerinin çoğu normal paketlerle birebir aynı özellikleri taşıyor. Analist paketleri değil olayları görür:
              olay motoru paketleri (saldırgan, varlık) çiftine göre gruplar. Ayrıntılar ve ayrık veride doğrulama (aynı test ortamının eğitimde kullanılmayan satırları): docs/G1_EDGE_MODEL_RAPORU.md.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}
