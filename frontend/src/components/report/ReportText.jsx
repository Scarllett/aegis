/**
 * Llama 3 rapor metnini GÜVENLİ şekilde gösterir.
 * HTML asla yorumlanmaz (dangerouslySetInnerHTML yok); metin React
 * tarafından kaçışlanır. Yalnızca şu biçimler tanınır:
 *   "1. madde" / "1) madde"  -> numaralı liste
 *   "- madde" / "* madde"    -> madde işaretli liste
 *   "**kalın**"              -> <strong>
 *   "# Başlık"               -> başlık
 */

function renderInline(text, keyPrefix) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={`${keyPrefix}-${i}`} className="font-semibold text-ink">
        {part.slice(2, -2)}
      </strong>
    ) : (
      part
    ),
  );
}

function parseBlocks(content) {
  const blocks = [];
  for (const raw of content.replace(/\r\n/g, "\n").split("\n")) {
    const line = raw.trim();
    if (!line) {
      blocks.push({ type: "gap" });
      continue;
    }
    const ordered = line.match(/^(\d+)[.)]\s+(.*)$/);
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const heading = line.match(/^#{1,4}\s+(.*)$/);
    const last = blocks[blocks.length - 1];
    if (ordered) {
      if (last?.type === "ol") last.items.push(ordered[2]);
      else blocks.push({ type: "ol", start: Number(ordered[1]), items: [ordered[2]] });
    } else if (bullet) {
      if (last?.type === "ul") last.items.push(bullet[1]);
      else blocks.push({ type: "ul", items: [bullet[1]] });
    } else if (heading) {
      blocks.push({ type: "h", text: heading[1] });
    } else {
      blocks.push({ type: "p", text: line });
    }
  }
  return blocks.filter((b, i, all) => b.type !== "gap" || (i > 0 && all[i - 1].type !== "gap"));
}

export default function ReportText({ content }) {
  const blocks = parseBlocks(String(content ?? ""));
  return (
    <div className="space-y-2 text-[13px] leading-relaxed text-ink-2">
      {blocks.map((block, i) => {
        const key = `b-${i}`;
        if (block.type === "gap") return null;
        if (block.type === "h")
          return <h4 key={key} className="pt-1 text-[13px] font-semibold text-ink">{renderInline(block.text, key)}</h4>;
        if (block.type === "p") return <p key={key}>{renderInline(block.text, key)}</p>;
        const List = block.type === "ol" ? "ol" : "ul";
        return (
          <List
            key={key}
            start={block.start}
            className={`space-y-1 pl-5 ${block.type === "ol" ? "list-decimal" : "list-disc"} marker:text-muted`}
          >
            {block.items.map((item, j) => (
              <li key={`${key}-${j}`}>{renderInline(item, `${key}-${j}`)}</li>
            ))}
          </List>
        );
      })}
    </div>
  );
}
