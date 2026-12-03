import { useState } from "react";
import { Bot, ChevronDown, Database, ShieldQuestion, TriangleAlert } from "lucide-react";
import { ACTION } from "../../config/theme";
import { formatDuration } from "../../utils/format";
import { ReportStatusBadge } from "../ui/Badges";
import { Skeleton } from "../ui/States";
import ReportText from "./ReportText";

const SOURCE_LABEL = {
  chromadb: "ChromaDB bilgi tabanı",
  json_fallback: "Yedek bilgi tabanı (tehditler.json)",
  none: "Bilgi tabanında eşleşme yok",
};

/** Llama 3'ün önerdiği aksiyonlar. UYGULANMAZ: analist onayı ve simüle güvenlik duvarı aşama B'dedir. */
function ProposedActions({ report }) {
  const actions = report?.actions ?? [];
  if (!actions.length) return null;
  return (
    <div className="mt-3 rounded border border-line bg-surface-2/60 p-2.5">
      <p className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted">
        <ShieldQuestion size={12} aria-hidden /> Önerilen aksiyonlar · uygulanmadı
      </p>
      <div className="flex flex-wrap gap-1.5">
        {actions.map((code) => (
          <span key={code} className="rounded border border-accent/40 bg-accent/10 px-2 py-0.5 text-[11px] text-accent" title={code}>
            {ACTION[code] ?? code}
          </span>
        ))}
      </div>
      {report.rejected_actions?.length > 0 && (
        <p className="mt-1.5 text-[11px] text-muted">
          Listede olmadığı için yok sayılan öneri: {report.rejected_actions.join(", ")}
        </p>
      )}
    </div>
  );
}

/** Çözümlenmiş rapor: özet + adımlar; biçim bozuksa ham metin gösterilir. */
function StructuredReport({ report }) {
  const [showRaw, setShowRaw] = useState(false);
  if (!report.format_ok) {
    return (
      <>
        <p className="mb-2 flex items-center gap-1.5 text-[11px] text-medium">
          <TriangleAlert size={12} aria-hidden /> Model istenen biçimde yanıt vermedi; ham metin gösteriliyor.
        </p>
        <ReportText content={report.content} />
        <ProposedActions report={report} />
      </>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-[13px] leading-relaxed text-ink">{report.summary}</p>
      <ol className="list-decimal space-y-1 pl-5 text-[13px] leading-relaxed text-ink-2 marker:text-muted">
        {report.steps.map((step, i) => <li key={i}>{step}</li>)}
      </ol>
      <ProposedActions report={report} />
      <button type="button" onClick={() => setShowRaw((v) => !v)} aria-expanded={showRaw}
        className="inline-flex items-center gap-1 text-[11px] text-ink-2 hover:text-ink">
        Modelin ham yanıtı <ChevronDown size={12} className={showRaw ? "rotate-180" : ""} aria-hidden />
      </button>
      {showRaw && (
        <pre className="rounded bg-surface-2 p-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-ink-2">{report.content}</pre>
      )}
    </div>
  );
}

export default function ReportPanel({ report, queuePosition }) {
  const [showContext, setShowContext] = useState(false);
  const status = report?.status ?? "pending";

  return (
    <section aria-labelledby="report-title" className="rounded-md border border-line bg-bg/40">
      <header className="flex items-center justify-between gap-2 border-b border-line px-3 py-2">
        <h3 id="report-title" className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-ink-2">
          <Bot size={14} aria-hidden /> Llama 3 müdahale raporu
        </h3>
        <ReportStatusBadge status={status} />
      </header>

      <div className="p-3" aria-live="polite" aria-busy={status === "pending" || status === "processing"}>
        {status === "pending" && (
          <div className="space-y-2">
            <p className="text-xs text-muted">
              Rapor kuyrukta{queuePosition ? ` (sıra: ${queuePosition})` : ""}. Llama 3 sırayla çalışır.
            </p>
            <Skeleton className="h-3 w-11/12" />
            <Skeleton className="h-3 w-9/12" />
            <Skeleton className="h-3 w-10/12" />
          </div>
        )}
        {status === "processing" && (
          <div className="space-y-2">
            <p className="text-xs text-accent">Llama 3 bilgi tabanındaki çözüm adımlarıyla analiz yapıyor…</p>
            <Skeleton className="h-3 w-11/12" />
            <Skeleton className="h-3 w-8/12" />
            <Skeleton className="h-3 w-10/12" />
            <Skeleton className="h-3 w-6/12" />
          </div>
        )}
        {status === "ready" && report?.content && <StructuredReport report={report} />}
        {status === "failed" && (
          <p className="text-[13px] text-critical">{report?.error ?? "Rapor üretilemedi."}</p>
        )}
        {status === "skipped" && (
          <p className="text-[13px] text-ink-2">{report?.error ?? "Bu olay için rapor üretilmedi."}</p>
        )}
      </div>

      {(report?.rag_documents?.length > 0 || report?.duration_ms != null) && (
        <footer className="border-t border-line px-3 py-2 text-[11px] text-muted">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {report?.rag_source && (
              <span className="inline-flex items-center gap-1">
                <Database size={12} aria-hidden /> Kaynak: {SOURCE_LABEL[report.rag_source] ?? report.rag_source}
              </span>
            )}
            {report?.duration_ms != null && <span>Süre: {formatDuration(report.duration_ms)}</span>}
            {report?.model && <span>Model: {report.model}</span>}
            {report?.rag_documents?.length > 0 && (
              <button
                type="button"
                onClick={() => setShowContext((v) => !v)}
                aria-expanded={showContext}
                className="ml-auto inline-flex items-center gap-1 text-ink-2 hover:text-ink"
              >
                Kullanılan belgeler <ChevronDown size={12} className={showContext ? "rotate-180" : ""} aria-hidden />
              </button>
            )}
          </div>
          {showContext && (
            <p className="mt-2 rounded bg-surface-2 p-2 font-mono text-[11px] leading-relaxed text-ink-2">
              {report.rag_documents.join(" · ")}
            </p>
          )}
        </footer>
      )}
    </section>
  );
}
