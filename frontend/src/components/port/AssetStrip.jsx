import { memo } from "react";
import { Link } from "react-router-dom";
import { SEVERITY, STATUS_COLOR } from "../../config/theme";
import { ASSET_WINDOW_MINUTES } from "../../hooks/useAssetStatus";

/** Liman varlıklarının tek satırlık durum özeti (açık olaylar + son 15 dk). */
function AssetStrip({ assets }) {
  return (
    <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
      {assets.map(({ asset, status, recent }) => {
        const color = status === "ok" ? STATUS_COLOR.ok : SEVERITY[status].color;
        const label = status === "ok" ? "Normal" : SEVERITY[status].label;
        return (
          <li key={asset.id}>
            <Link
              to={`/varliklar?varlik=${asset.id}`}
              className="flex items-center gap-2 rounded-md border border-line bg-surface-2 px-2.5 py-2 hover:border-line-strong"
              title={`${asset.name}: açık veya son ${ASSET_WINDOW_MINUTES} dk içinde açılmış ${recent} olay`}
            >
              <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden />
              <span className="min-w-0">
                <span className="block truncate text-[12px] font-medium text-ink">{asset.short}</span>
                <span className="block truncate text-[10px] text-muted">
                  {label}
                  {recent > 0 && ` · ${recent} olay`}
                </span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default memo(AssetStrip);
