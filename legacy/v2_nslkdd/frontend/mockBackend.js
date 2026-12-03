/**
 * ÖRNEK VERİ — Tarayıcı içinde çalışan sahte AEGIS backend'i.
 *
 * Backend v2'nin (backend/aegis_api) veri şemasını ve WebSocket olaylarını
 * birebir taklit eder: alert.created, report.updated, stats.updated.
 * Böylece Adım 4.3'te yalnızca veri kaynağı değiştirilir, UI aynı kalır.
 *
 * Üretilen hiçbir kayıt gerçek değildir: id'ler "mock-" ile başlar ve
 * rapor metinleri "ÖRNEK RAPOR" başlığı taşır.
 */

import modelMetrics from "./modelMetrics.json";
import { assetForService } from "../../config/portAssets";

const TRAFFIC_INTERVAL_MS = 1400;
const MAX_ALERTS = 1000;
const TIMELINE_MINUTES = 60;

// --- NSL-KDD'den esinlenen trafik şablonları -------------------------------

const TEMPLATES = {
  Normal: [
    { label: "normal", protocol_type: "tcp", service: "http", flag: "SF", src_bytes: [180, 420], dst_bytes: [900, 9000], count: [1, 12], srv_count: [1, 20] },
    { label: "normal", protocol_type: "tcp", service: "smtp", flag: "SF", src_bytes: [600, 2400], dst_bytes: [300, 500], count: [1, 4], srv_count: [1, 4] },
    { label: "normal", protocol_type: "udp", service: "domain_u", flag: "SF", src_bytes: [30, 50], dst_bytes: [40, 120], count: [1, 300], srv_count: [1, 300] },
    { label: "normal", protocol_type: "tcp", service: "ftp_data", flag: "SF", src_bytes: [200, 8000], dst_bytes: [0, 0], count: [1, 6], srv_count: [1, 10] },
  ],
  DoS: [
    { label: "neptune", protocol_type: "tcp", service: "private", flag: "S0", src_bytes: [0, 0], dst_bytes: [0, 0], count: [120, 511], srv_count: [5, 25] },
    { label: "neptune", protocol_type: "tcp", service: "private", flag: "REJ", src_bytes: [0, 0], dst_bytes: [0, 0], count: [130, 280], srv_count: [8, 20] },
    { label: "smurf", protocol_type: "icmp", service: "ecr_i", flag: "SF", src_bytes: [1032, 1032], dst_bytes: [0, 0], count: [400, 511], srv_count: [400, 511] },
    { label: "back", protocol_type: "tcp", service: "http", flag: "SF", src_bytes: [54540, 54540], dst_bytes: [7300, 8314], count: [1, 4], srv_count: [1, 4] },
    { label: "apache2", protocol_type: "tcp", service: "http", flag: "RSTR", src_bytes: [0, 400], dst_bytes: [0, 0], count: [20, 80], srv_count: [20, 80] },
  ],
  Probe: [
    { label: "satan", protocol_type: "tcp", service: "telnet", flag: "REJ", src_bytes: [0, 0], dst_bytes: [0, 0], count: [1, 4], srv_count: [1, 3] },
    { label: "ipsweep", protocol_type: "icmp", service: "eco_i", flag: "SF", src_bytes: [8, 18], dst_bytes: [0, 0], count: [1, 2], srv_count: [10, 60] },
    { label: "portsweep", protocol_type: "tcp", service: "private", flag: "RSTR", src_bytes: [0, 0], dst_bytes: [0, 0], count: [1, 3], srv_count: [1, 2] },
    { label: "nmap", protocol_type: "tcp", service: "finger", flag: "S0", src_bytes: [0, 0], dst_bytes: [0, 0], count: [1, 2], srv_count: [1, 2] },
    { label: "saint", protocol_type: "tcp", service: "ftp", flag: "REJ", src_bytes: [0, 0], dst_bytes: [0, 0], count: [1, 3], srv_count: [1, 3] },
  ],
  R2L: [
    { label: "guess_passwd", protocol_type: "tcp", service: "telnet", flag: "RSTO", src_bytes: [125, 126], dst_bytes: [179, 180], count: [1, 2], srv_count: [1, 2] },
    { label: "warezmaster", protocol_type: "tcp", service: "ftp_data", flag: "SF", src_bytes: [0, 0], dst_bytes: [5000, 280000], count: [1, 2], srv_count: [1, 2] },
    { label: "ftp_write", protocol_type: "tcp", service: "ftp", flag: "SF", src_bytes: [180, 900], dst_bytes: [300, 1200], count: [1, 1], srv_count: [1, 1] },
    { label: "imap", protocol_type: "tcp", service: "imap4", flag: "SF", src_bytes: [1400, 2600], dst_bytes: [300, 700], count: [1, 2], srv_count: [1, 2] },
  ],
  U2R: [
    { label: "buffer_overflow", protocol_type: "tcp", service: "telnet", flag: "SF", src_bytes: [1500, 2900], dst_bytes: [3000, 9500], count: [1, 2], srv_count: [1, 2] },
    { label: "rootkit", protocol_type: "tcp", service: "telnet", flag: "SF", src_bytes: [700, 1800], dst_bytes: [1200, 4000], count: [1, 1], srv_count: [1, 1] },
    { label: "loadmodule", protocol_type: "tcp", service: "telnet", flag: "SF", src_bytes: [600, 1200], dst_bytes: [800, 2500], count: [1, 1], srv_count: [1, 1] },
  ],
};

// Gerçekçi dağılım: trafiğin çoğu normal; saldırıların çoğu DoS ve Probe
const TRAFFIC_MIX = [
  ["Normal", 0.56],
  ["DoS", 0.27],
  ["Probe", 0.11],
  ["R2L", 0.05],
  ["U2R", 0.01],
];

const RAG_DOCS = {
  DoS: "Kategori: DoS | Açıklama: Hizmet aksatma saldırısı (Denial of Service). Sistemin kaynaklarını tüketerek erişilemez hale getirir. | Çözüm: Trafik filtreleme kurallarını sıkılaştırın, rate limiting (hız sınırlaması) uygulayın ve gereksiz portları kapatın.",
  Probe: "Kategori: Probe | Açıklama: Ağ taraması ve keşif (Port Scanning vb.). Saldırgan sistemdeki zafiyetleri bulmaya çalışır. | Çözüm: Güvenlik duvarı loglarını inceleyin, dışarıya açık portları kısıtlayın ve IDS/IPS sistemindeki tarama alarmlarını kontrol edin.",
  R2L: "Kategori: R2L | Açıklama: Uzaktan yerel ağa sızma (Remote to Local). Yetkisiz bir kullanıcının sisteme erişim sağlaması. | Çözüm: Tüm hesaplarda 2FA zorunlu kılın, varsayılan parolaları değiştirin ve şüpheli IP adreslerini anında engelleyin.",
  U2R: "Kategori: U2R | Açıklama: Yetki yükseltme (User to Root). Standart bir kullanıcının yönetici (root) hakları elde etmesi. | Çözüm: Sistem güncellemelerini ve yama yönetimini derhal yapın, root erişim loglarını denetleyin ve ayrıcalıklı erişim yönetimini (PAM) sıkılaştırın.",
};

const REPORT_BODY = {
  DoS: `**Durum Özeti:** {service} servisine yönelik yoğun bağlantı denemeleri tespit edildi ({count} bağlantı). Trafik deseni bir hizmet aksatma (DoS) saldırısıyla uyumlu.

**Olası Etki:** Hedef sistemin yanıt veremez hâle gelmesi ve liman operasyonlarında gecikme.

**Acil Aksiyon Adımları:**
1. Kaynak adresleri güvenlik duvarında geçici olarak engelleyin.
2. İlgili servis için rate limiting (hız sınırlaması) uygulayın.
3. Kullanılmayan portları kapatın ve trafik filtreleme kurallarını sıkılaştırın.
4. Servis erişilebilirliğini izleyin; kesinti sürerse yedek bağlantıya geçin.`,
  Probe: `**Durum Özeti:** {service} üzerinden ağ taraması / keşif faaliyeti tespit edildi. Saldırgan açık portları ve zafiyetleri araştırıyor olabilir.

**Olası Etki:** Doğrudan zarar yok; ancak ardından gelecek hedefli bir saldırının hazırlığı olabilir.

**Acil Aksiyon Adımları:**
1. Güvenlik duvarı loglarında aynı kaynaktan gelen diğer denemeleri inceleyin.
2. Dışarıya açık portları gözden geçirip gereksiz olanları kapatın.
3. IDS/IPS tarama alarmlarını kontrol edin ve kaynağı izleme listesine alın.`,
  R2L: `**Durum Özeti:** {service} servisi üzerinden yetkisiz uzaktan erişim girişimi tespit edildi. Parola tahmini veya kimlik doğrulama atlatma denemesi olabilir.

**Olası Etki:** Saldırganın liman ağındaki bir sisteme kullanıcı yetkisiyle erişmesi.

**Acil Aksiyon Adımları:**
1. Şüpheli kaynak adresini anında engelleyin.
2. İlgili sistemdeki oturum ve giriş loglarını inceleyin.
3. Etkilenen hesapların parolalarını sıfırlayın, varsayılan parolaları değiştirin.
4. Uzaktan erişimde 2FA'yı zorunlu kılın.`,
  U2R: `**Durum Özeti:** {service} oturumunda yetki yükseltme belirtisi tespit edildi. Standart bir kullanıcının yönetici (root) hakları elde etmeye çalıştığı değerlendiriliyor.

**Olası Etki:** Sistemin tamamen ele geçirilmesi; OT sistemlerinde operasyonel güvenlik riski.

**Acil Aksiyon Adımları:**
1. Etkilenen sistemi ağdan izole etmeyi değerlendirin.
2. Root erişim loglarını ve son yüklenen modülleri denetleyin.
3. Bekleyen güvenlik yamalarını derhal uygulayın.
4. Ayrıcalıklı erişim yönetimini (PAM) sıkılaştırın ve olay müdahale ekibini bilgilendirin.`,
};

// --- yardımcılar -------------------------------------------------------------

const rand = (min, max) => min + Math.random() * (max - min);
const randInt = ([min, max]) => Math.round(rand(min, max));
const pick = (items) => items[Math.floor(Math.random() * items.length)];
const nowIso = () => new Date().toISOString();
const minuteKey = (date) => {
  const d = new Date(date);
  d.setSeconds(0, 0);
  return d.toISOString();
};

function weightedCategory() {
  let r = Math.random();
  for (const [category, weight] of TRAFFIC_MIX) {
    if ((r -= weight) <= 0) return category;
  }
  return "Normal";
}

function mockId() {
  return "mock-" + crypto.randomUUID();
}

function computeSeverity(category, confidence) {
  const levels = ["low", "medium", "high", "critical"];
  const base = { U2R: "critical", R2L: "critical", DoS: "high", Probe: "medium" }[category] ?? "low";
  let index = levels.indexOf(base);
  if (confidence < 0.7) index = Math.max(index - 1, 0);
  return levels[index];
}

function buildProbabilities(predicted, confidence) {
  const classes = ["Normal", "DoS", "Probe", "R2L", "U2R"];
  const rest = classes.filter((c) => c !== predicted);
  let remaining = 1 - confidence;
  const probs = { [predicted]: confidence };
  rest.forEach((c, i) => {
    const share = i === rest.length - 1 ? remaining : remaining * Math.random();
    probs[c] = share;
    remaining -= share;
  });
  return Object.fromEntries(classes.map((c) => [c, Math.round(probs[c] * 10000) / 10000]));
}

function buildFeatures(template) {
  return {
    duration: 0,
    protocol_type: template.protocol_type,
    service: template.service,
    flag: template.flag,
    src_bytes: randInt(template.src_bytes),
    dst_bytes: randInt(template.dst_bytes),
    land: 0, wrong_fragment: 0, urgent: 0, hot: template.label === "buffer_overflow" ? 2 : 0,
    num_failed_logins: template.label === "guess_passwd" ? 1 : 0,
    logged_in: ["SF"].includes(template.flag) ? 1 : 0,
    num_compromised: 0, root_shell: template.label === "rootkit" ? 1 : 0, su_attempted: 0,
    num_root: 0, num_file_creations: 0, num_shells: 0, num_access_files: 0,
    num_outbound_cmds: 0, is_host_login: 0, is_guest_login: 0,
    count: randInt(template.count),
    srv_count: randInt(template.srv_count),
    serror_rate: template.flag === "S0" ? 1 : 0,
    srv_serror_rate: template.flag === "S0" ? 1 : 0,
    rerror_rate: template.flag === "REJ" ? 1 : 0,
    srv_rerror_rate: template.flag === "REJ" ? 1 : 0,
    same_srv_rate: Math.round(rand(0.02, 1) * 100) / 100,
    diff_srv_rate: Math.round(rand(0, 0.1) * 100) / 100,
    srv_diff_host_rate: 0,
    dst_host_count: 255,
    dst_host_srv_count: randInt([1, 255]),
    dst_host_same_srv_rate: Math.round(rand(0, 1) * 100) / 100,
    dst_host_diff_srv_rate: Math.round(rand(0, 0.1) * 100) / 100,
    dst_host_same_src_port_rate: 0,
    dst_host_srv_diff_host_rate: 0,
    dst_host_serror_rate: template.flag === "S0" ? 1 : 0,
    dst_host_srv_serror_rate: template.flag === "S0" ? 1 : 0,
    dst_host_rerror_rate: template.flag === "REJ" ? 1 : 0,
    dst_host_srv_rerror_rate: template.flag === "REJ" ? 1 : 0,
  };
}

const CATEGORY_OF_LABEL = Object.fromEntries(
  Object.entries(TEMPLATES).flatMap(([cat, list]) => list.map((t) => [t.label, cat])),
);

// --- sahte backend -----------------------------------------------------------

class MockBackend {
  constructor() {
    this.alerts = new Map(); // id -> tam kayıt (eskiden yeniye)
    this.queue = [];
    this.listeners = new Set();
    this.timer = null;
    this.workerBusy = false;
    this.startedAt = nowIso();
    this.startedMs = Date.now();
    this.stats = {
      total: 0, normal: 0, anomalies: 0, evaluated: 0, correct: 0,
      byCategory: { DoS: 0, Probe: 0, R2L: 0, U2R: 0 },
      bySeverity: { low: 0, medium: 0, high: 0, critical: 0 },
      timeline: new Map(),
    };
    this.statsDirty = false;
    this.seedHistory();
  }

  // Sayfa açıldığında boş görünmesin diye son 30 dakikalık örnek geçmiş
  seedHistory() {
    const now = Date.now();
    for (let i = 0; i < 260; i++) {
      const at = new Date(now - (30 * 60 * 1000) + i * (30 * 60 * 1000 / 260));
      const record = this.ingest(at, { seeded: true });
      if (record) {
        const ready = Math.random() > 0.08;
        Object.assign(record.report, {
          status: ready ? "ready" : "failed",
          content: ready ? this.renderReport(record) : null,
          model: ready ? "llama3" : null,
          rag_context: RAG_DOCS[record.category],
          rag_source: "chromadb",
          error: ready ? null : "Llama 3 zaman aşımına uğradı.",
          started_at: at.toISOString(),
          completed_at: at.toISOString(),
          duration_ms: Math.round(rand(6000, 22000)),
        });
      }
    }
    this.statsDirty = false;
  }

  ingest(at = new Date(), { seeded = false } = {}) {
    const truth = weightedCategory();
    const template = pick(TEMPLATES[truth]);
    const features = buildFeatures(template);

    // Model gerçeğe yakın davranır: R2L/U2R'nin çoğunu kaçırır (bkz. metrics.json)
    const missRate = { Normal: 0.03, DoS: 0.12, Probe: 0.25, R2L: 0.6, U2R: 0.7 }[truth];
    let predicted = truth;
    if (Math.random() < missRate) predicted = truth === "Normal" ? pick(["DoS", "Probe"]) : "Normal";
    const confidence = Math.round(rand(predicted === truth ? 0.82 : 0.55, 1) * 10000) / 10000;

    const s = this.stats;
    s.total += 1;
    s.evaluated += 1;
    if (predicted === truth) s.correct += 1;
    const key = minuteKey(at);
    const bucket = s.timeline.get(key) ?? { normal: 0, attack: 0 };
    bucket[predicted === "Normal" ? "normal" : "attack"] += 1;
    s.timeline.set(key, bucket);
    this.statsDirty = true;

    if (predicted === "Normal") {
      s.normal += 1;
      return null;
    }

    s.anomalies += 1;
    const severity = computeSeverity(predicted, confidence);
    s.byCategory[predicted] += 1;
    s.bySeverity[severity] += 1;

    const record = {
      id: mockId(),
      created_at: at.toISOString(),
      category: predicted,
      confidence,
      probabilities: buildProbabilities(predicted, confidence),
      severity,
      asset: assetForService(features.service),
      model_version: "2.0.0-multiclass",
      ground_truth: {
        label: template.label,
        category: CATEGORY_OF_LABEL[template.label],
        matches_prediction: CATEGORY_OF_LABEL[template.label] === predicted,
      },
      traffic: {
        protocol_type: features.protocol_type, service: features.service, flag: features.flag,
        duration: features.duration, src_bytes: features.src_bytes, dst_bytes: features.dst_bytes,
        count: features.count, srv_count: features.srv_count,
      },
      features,
      report: {
        status: "pending", content: null, model: null, rag_context: null, rag_source: null,
        error: null, started_at: null, completed_at: null, duration_ms: null,
      },
      _mock: true,
    };
    this.alerts.set(record.id, record);
    if (this.alerts.size > MAX_ALERTS) this.alerts.delete(this.alerts.keys().next().value);
    if (!seeded) {
      this.queue.push(record.id);
      this.emit("alert.created", summary(record));
      this.runWorker();
    }
    return record;
  }

  renderReport(record) {
    const body = REPORT_BODY[record.category]
      .replaceAll("{service}", record.traffic.service)
      .replaceAll("{count}", String(record.traffic.count));
    return `ÖRNEK RAPOR — Bu metin gerçek Llama 3 çıktısı değildir.\n\n${body}`;
  }

  async runWorker() {
    if (this.workerBusy) return;
    this.workerBusy = true;
    while (this.queue.length) {
      const id = this.queue.shift();
      const record = this.alerts.get(id);
      if (!record) continue;
      const started = Date.now();
      Object.assign(record.report, { status: "processing", started_at: nowIso() });
      this.emit("report.updated", clone(record));
      await sleep(rand(2500, 6000));
      const ok = Math.random() > 0.08;
      Object.assign(record.report, {
        status: ok ? "ready" : "failed",
        content: ok ? this.renderReport(record) : null,
        model: ok ? "llama3" : null,
        rag_context: RAG_DOCS[record.category],
        rag_source: "chromadb",
        error: ok ? null : "Llama 3 zaman aşımına uğradı.",
        completed_at: nowIso(),
        duration_ms: Date.now() - started,
      });
      this.emit("report.updated", clone(record));
    }
    this.workerBusy = false;
  }

  // --- REST karşılıkları ---

  getStats() {
    const s = this.stats;
    const reports = { pending: 0, processing: 0, ready: 0, failed: 0, skipped: 0 };
    for (const r of this.alerts.values()) reports[r.report.status] += 1;
    const timeline = [];
    const now = Date.now();
    for (let i = TIMELINE_MINUTES - 1; i >= 0; i--) {
      const key = minuteKey(now - i * 60000);
      timeline.push({ minute: key, ...(s.timeline.get(key) ?? { normal: 0, attack: 0 }) });
    }
    return {
      started_at: this.startedAt,
      total_analyzed: s.total,
      normal: s.normal,
      anomalies: s.anomalies,
      stored_alerts: this.alerts.size,
      by_category: { ...s.byCategory },
      by_severity: { ...s.bySeverity },
      reports,
      report_queue: this.queue.length,
      live_accuracy: {
        evaluated: s.evaluated,
        correct: s.correct,
        ratio: s.evaluated ? Math.round((s.correct / s.evaluated) * 10000) / 10000 : null,
      },
      timeline,
    };
  }

  /** Backend v2 GET /api/alerts ile aynı filtreler */
  listAlerts({ limit = 50, offset = 0, category, severity, asset, since, q } = {}) {
    const query = q?.trim().toLowerCase();
    const items = [...this.alerts.values()].reverse().filter((r) => {
      if (category && r.category !== category) return false;
      if (severity && r.severity !== severity) return false;
      if (asset && r.asset !== asset) return false;
      if (since && r.created_at < since) return false;
      if (query) {
        const haystack = [r.id, r.category, r.ground_truth.label, r.traffic.service, r.traffic.protocol_type, r.asset]
          .join(" ").toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });
    return { total: items.length, items: items.slice(offset, offset + limit).map(summary) };
  }

  getAlert(id) {
    const record = this.alerts.get(id);
    return record ? clone(record) : null;
  }

  getHealth() {
    return {
      status: "ok",
      server_time: nowIso(),
      uptime_seconds: Math.round((Date.now() - this.startedMs) / 1000),
      components: {
        api: { status: "ok", version: "2.0.0 (örnek)" },
        knowledge_base: { status: "ok", source: "chromadb", documents: 4 },
        llm: { status: "ok", model: "llama3", model_available: true },
        report_worker: { status: "ok", queue_size: this.queue.length, queue_capacity: 100 },
        websocket: { status: "ok", clients: this.listeners.size },
      },
    };
  }

  getModelMetrics() {
    return modelMetrics;
  }

  // --- WebSocket karşılığı ---

  subscribe(listener) {
    this.listeners.add(listener);
    listener(envelope("hello", { version: "2.0.0 (örnek)", stats: this.getStats() }));
    if (!this.timer) this.start();
    return () => {
      this.listeners.delete(listener);
      if (!this.listeners.size) this.stop();
    };
  }

  emit(type, data) {
    const message = envelope(type, data);
    this.listeners.forEach((listener) => listener(message));
  }

  start() {
    this.timer = setInterval(() => this.ingest(), TRAFFIC_INTERVAL_MS);
    this.statsTimer = setInterval(() => {
      if (this.statsDirty) {
        this.statsDirty = false;
        this.emit("stats.updated", this.getStats());
      }
    }, 1000);
  }

  stop() {
    clearInterval(this.timer);
    clearInterval(this.statsTimer);
    this.timer = null;
  }
}

function summary(record) {
  return {
    id: record.id,
    created_at: record.created_at,
    category: record.category,
    confidence: record.confidence,
    severity: record.severity,
    asset: record.asset,
    ground_truth: { ...record.ground_truth },
    traffic: { ...record.traffic },
    report: {
      status: record.report.status,
      error: record.report.error,
      duration_ms: record.report.duration_ms,
    },
  };
}

const clone = (value) => structuredClone(value);
const envelope = (type, data) => ({ type, data, ts: nowIso() });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export const mockBackend = new MockBackend();
