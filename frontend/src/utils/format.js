const numberFormat = new Intl.NumberFormat("tr-TR");
const timeFormat = new Intl.DateTimeFormat("tr-TR", {
  hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
});
const dateTimeFormat = new Intl.DateTimeFormat("tr-TR", {
  day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
});
const minuteFormat = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", hour12: false });

export const formatNumber = (value) => (value == null ? "—" : numberFormat.format(value));
export const formatTime = (iso) => (iso ? timeFormat.format(new Date(iso)) : "—");
export const formatDateTime = (iso) => (iso ? dateTimeFormat.format(new Date(iso)) : "—");
export const formatMinute = (iso) => (iso ? minuteFormat.format(new Date(iso)) : "");

export const formatPercent = (ratio, digits = 0) =>
  ratio == null ? "—" : `%${(ratio * 100).toLocaleString("tr-TR", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`;

export function formatBytes(value) {
  if (value == null) return "—";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} KB`;
  return `${(value / 1024 / 1024).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} MB`;
}

export function formatDuration(ms) {
  if (ms == null) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} sn`;
}

export function formatUptime(seconds) {
  if (seconds == null) return "—";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return h ? `${h} sa ${m} dk` : m ? `${m} dk ${s} sn` : `${s} sn`;
}

export function timeAgo(iso, now = Date.now()) {
  if (!iso) return "—";
  const diff = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (diff < 5) return "şimdi";
  if (diff < 60) return `${diff} sn önce`;
  if (diff < 3600) return `${Math.floor(diff / 60)} dk önce`;
  return `${Math.floor(diff / 3600)} sa önce`;
}

export const shortId = (id) => (id ? id.replace(/^mock-/, "").slice(0, 8) : "—");
