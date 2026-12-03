/**
 * Önem seviyesi, saldırı ailesi, tür, kanıt, aksiyon ve durum meta verisi.
 * Renk kuralı: kırmızı/turuncu/sarı yalnızca ÖNEM SEVİYESİ içindir.
 * Saldırı aileleri kategorik paleti kullanır.
 */

export const SEVERITY = {
  critical: { label: "Kritik", color: "#ff3b4e", rank: 3 },
  high: { label: "Yüksek", color: "#ff8a1f", rank: 2 },
  medium: { label: "Orta", color: "#f5c518", rank: 1 },
  low: { label: "Düşük", color: "#8796a5", rank: 0 },
};
export const SEVERITY_ORDER = ["critical", "high", "medium", "low"];

/** Edge-IIoTset saldırı aileleri (backend: ml/edge/edge_mapping.py FAMILIES ile aynı anahtarlar) */
export const FAMILY = {
  ddos: { label: "DoS/DDoS", short: "DDoS", description: "Hizmet aksatma", color: "#3987e5" },
  recon: { label: "Keşif", short: "Keşif", description: "Tarama ve parmak izi", color: "#199e70" },
  mitm: { label: "Ortadaki Adam", short: "MITM", description: "Trafiği dinleme/değiştirme", color: "#9085e9" },
  injection: { label: "Enjeksiyon", short: "Enj.", description: "Web uygulaması saldırısı", color: "#d55181" },
  malware: { label: "Kötü Amaçlı Yazılım", short: "Zararlı", description: "Arka kapı, fidye, parola", color: "#a6775a" },
};
export const FAMILY_ORDER = ["ddos", "recon", "mitm", "injection", "malware"];

/** 14 saldırı türünün Türkçe adları */
export const ATTACK_TYPE = {
  DDoS_UDP: "UDP seli", DDoS_ICMP: "ICMP seli", DDoS_TCP: "TCP SYN seli", DDoS_HTTP: "HTTP seli",
  Port_Scanning: "Port taraması", Fingerprinting: "Parmak izi", Vulnerability_scanner: "Zafiyet taraması",
  MITM: "ARP zehirlemesi", SQL_injection: "SQL enjeksiyonu", XSS: "XSS", Uploading: "Dosya yükleme",
  Ransomware: "Fidye yazılımı", Backdoor: "Arka kapı", Password: "Parola saldırısı",
};

/** Kanıt etiketleri (backend: ml/edge/features.py EVIDENCE_LABELS) */
export const EVIDENCE = {
  icerik_kalibi: "İçerikte saldırı kalıbı",
  http_istegi: "HTTP isteği",
  cok_hedef: "Çok sayıda hedef",
  cok_port: "Çok sayıda port",
  cok_kaynak: "Çok sayıda kaynak",
};

/** Bilgi tabanındaki aksiyon kodları (backend/tehditler.json aksiyon_kodlari) */
export const ACTION = {
  kaynak_ip_engelle: "Kaynak IP'yi engelle",
  oran_sinirla: "Hız sınırı uygula",
  port_kapat: "Portu kapat",
  varligi_izole_et: "Varlığı izole et",
  hesap_kilitle: "Hesabı kilitle",
  waf_kurali_ekle: "WAF kuralı ekle",
  arp_statik_kayit: "Statik ARP kaydı",
  izlemeyi_artir: "İzlemeyi artır",
};

export const INCIDENT_STATUS = {
  open: { label: "Açık", tone: "critical" },
  closed: { label: "Kapandı", tone: "muted" },
};

/** Karşı taraf gösterimi: "external" dış (sahte olabilir) kaynaklar, "" IP'siz trafik */
export const peerLabel = (peer) => (peer === "external" ? "Dış kaynaklar" : peer ? peer : "IP'siz trafik");
export const targetLabel = (target) => (target === "network" ? "Ağ geneli" : target);

export const REPORT_STATUS = {
  pending: { label: "Kuyrukta", tone: "muted" },
  processing: { label: "Hazırlanıyor", tone: "accent" },
  ready: { label: "Hazır", tone: "ok" },
  failed: { label: "Hata", tone: "critical" },
  skipped: { label: "Atlandı", tone: "muted" },
};

export const STATUS_COLOR = {
  ok: "#22e07a",
  normal: "#22e07a",
  attack: "#ff3b4e",
  degraded: "#f5c518",
  down: "#ff3b4e",
  accent: "#2bb3d9",
  muted: "#7a8a99",
  critical: "#ff3b4e",
};

/** Grafikler için ortak renkler */
export const CHART = {
  grid: "#1f2a33",
  axis: "#7a8a99",
  surface: "#11161b",
  other: "#5b6876",
};
