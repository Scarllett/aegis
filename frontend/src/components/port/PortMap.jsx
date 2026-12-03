import { memo } from "react";
import { motion } from "framer-motion";
import { SEVERITY, STATUS_COLOR } from "../../config/theme";

/**
 * KURGUSAL "Örnek Liman"ın şematik haritası (gerçek bir limanın planı değildir).
 * Varlık düğümleri açık olaylara ve son 15 dakikadaki en yüksek önem seviyesine göre renklenir;
 * yeni olay geldiğinde düğüm bir kez dalga yayar (sürekli yanıp sönme yok).
 */

const NODE_POSITION = {
  gate: { x: 110, y: 120 },
  tos: { x: 255, y: 92 },
  pcs: { x: 330, y: 150 },
  web: { x: 455, y: 70 },
  cctv: { x: 600, y: 230 },
  ot: { x: 640, y: 335 },
  vts: { x: 150, y: 330 },
  network: { x: 330, y: 262 },
};

function Crane({ x }) {
  return (
    <g stroke="#2b3944" strokeWidth="3" fill="none" strokeLinecap="round">
      <line x1={x} y1={350} x2={x} y2={270} />
      <line x1={x + 26} y1={350} x2={x + 26} y2={270} />
      <line x1={x - 14} y1={270} x2={x + 50} y2={270} />
      <line x1={x + 50} y1={270} x2={x + 50} y2={388} strokeWidth="1.5" strokeDasharray="3 3" />
    </g>
  );
}

function Node({ entry, selected, onSelect }) {
  const { asset, status, recent, last } = entry;
  const pos = NODE_POSITION[asset.id];
  const color = status === "ok" ? STATUS_COLOR.ok : SEVERITY[status].color;
  const statusLabel = status === "ok" ? "Normal" : SEVERITY[status].label;
  return (
    <g
      transform={`translate(${pos.x} ${pos.y})`}
      className="cursor-pointer outline-none"
      role="button"
      tabIndex={0}
      aria-pressed={selected}
      aria-label={`${asset.name}: ${statusLabel}, son 15 dakikada ${recent} olay`}
      onClick={() => onSelect(asset.id)}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect(asset.id))}
    >
      {last && status !== "ok" && (
        <motion.circle
          key={last.id}
          r={16}
          fill="none"
          stroke={color}
          strokeWidth={2}
          initial={{ r: 16, opacity: 0.9 }}
          animate={{ r: 38, opacity: 0 }}
          transition={{ duration: 1.4, ease: "easeOut" }}
        />
      )}
      {selected && <circle r={24} fill="none" stroke="#2bb3d9" strokeWidth={2} strokeDasharray="4 3" />}
      <circle r={16} fill={`${color}26`} stroke={color} strokeWidth={2.5} />
      <circle r={5} fill={color} />
      <text y={34} textAnchor="middle" className="fill-ink text-[12px] font-semibold">{asset.short}</text>
      <text y={48} textAnchor="middle" className="fill-muted text-[10px]">
        {statusLabel}{recent ? ` · ${recent}` : ""}
      </text>
    </g>
  );
}

function PortMap({ assets, selectedId, onSelect }) {
  return (
    <svg viewBox="0 0 800 460" className="h-auto w-full" role="group" aria-label="Örnek Liman şematik varlık haritası">
      {/* Deniz */}
      <rect x="0" y="388" width="800" height="72" fill="#0e1a26" />
      {[404, 420, 436].map((y) => (
        <path key={y} d={`M0 ${y} q 25 -6 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0`} fill="none" stroke="#16304a" strokeWidth="1.5" />
      ))}
      <text x="780" y="450" textAnchor="end" className="fill-muted text-[10px] tracking-widest uppercase">Deniz</text>

      {/* Rıhtım */}
      <rect x="250" y="350" width="550" height="38" fill="#141c23" stroke="#1f2a33" />
      <text x="262" y="374" className="fill-muted text-[10px] tracking-widest uppercase">Rıhtım</text>
      {[470, 560, 650, 740].map((x) => <Crane key={x} x={x - 10} />)}

      {/* Gemi */}
      <path d="M520 396 h220 l-18 24 h-188 z" fill="#1a2733" stroke="#2b3944" />

      {/* Konteyner sahası */}
      <rect x="470" y="170" width="300" height="120" rx="4" fill="#12181e" stroke="#1f2a33" />
      {Array.from({ length: 4 }, (_, row) =>
        Array.from({ length: 9 }, (_, col) => (
          <rect key={`${row}-${col}`} x={482 + col * 31} y={182 + row * 25} width="26" height="17" rx="1.5"
            fill={["#1d2a36", "#202b26", "#2a2230", "#1c2630"][(row + col) % 4]} />
        )),
      )}
      <text x="482" y="164" className="fill-muted text-[10px] tracking-widest uppercase">Konteyner sahası</text>

      {/* Liman binası ve DMZ */}
      <rect x="200" y="40" width="190" height="150" rx="4" fill="#12181e" stroke="#1f2a33" />
      <text x="212" y="58" className="fill-muted text-[10px] tracking-widest uppercase">Liman binası · IT</text>
      <rect x="415" y="30" width="80" height="80" rx="4" fill="#12181e" stroke="#1f2a33" strokeDasharray="4 3" />
      <text x="425" y="46" className="fill-muted text-[10px] tracking-widest uppercase">DMZ</text>

      {/* Kapı ve yol */}
      <rect x="60" y="80" width="100" height="70" rx="4" fill="#12181e" stroke="#1f2a33" />
      <text x="70" y="96" className="fill-muted text-[10px] tracking-widest uppercase">Giriş</text>
      <path d="M0 120 H60 M160 120 H210 M110 150 V240 H470" fill="none" stroke="#1c252e" strokeWidth="10" />

      {/* VTS kulesi */}
      <rect x="120" y="270" width="60" height="80" rx="3" fill="#12181e" stroke="#1f2a33" />
      <text x="128" y="286" className="fill-muted text-[10px] tracking-widest uppercase">VTS</text>

      {/* Ağ omurgası (IP'siz trafik ve ağ geneli olaylar) */}
      <path d="M330 262 H470 M330 262 V190 M330 262 L180 300" fill="none" stroke="#1f2a33" strokeWidth="1.5" strokeDasharray="2 4" />

      {assets.map((entry) => (
        <Node key={entry.asset.id} entry={entry} selected={entry.asset.id === selectedId} onSelect={onSelect} />
      ))}
    </svg>
  );
}

export default memo(PortMap);
