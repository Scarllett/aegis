"""
Durum takipli özellik çıkarıcı (içerik + bağlantı + pencere).

Neden gerekli: Edge-IIoTset'te her satır tek bir PAKET. İçeriksiz bir ACK paketi,
hangi saldırı oturumuna ait olduğunu tek başına söylemez. Gerçek saldırı tespit
sistemleri (ör. Suricata, Zeek) bağlantının durumunu takip eder: oturumun önceki
paketlerinde SQL kalıbı görüldüyse, o oturumdaki tüm paketler o saldırıya aittir.

Kurallar
- Yalnızca GENEL saldırı kalıpları kullanılır (UNION SELECT, <script, ../ ...).
  Test ortamına özgü adlar (ör. "DVWA", "sqli") özellik yapılmaz.
- IP, port ve zaman MODELE girmez; yalnızca bağlantıyı/pencereyi tanımlamak
  (gruplama anahtarı) için kullanılır.
- Eğitim (train.py) ve canlı simülatör AYNI sınıfı kullanır: process_packet()
  her paketi sırayla işler ve o ana kadarki duruma göre özellik üretir.
"""

from __future__ import annotations

import binascii
import math
import re
from collections import Counter, OrderedDict, deque
from urllib.parse import unquote_plus

EMPTY = {"", "0", "0.0", "nan", "None"}

SQL_PATTERN = re.compile(
    r"union\s+(all\s+)?select|select\s+.+\s+from|insert\s+into|drop\s+table|"
    r"\bor\s+\d+\s*=\s*\d+|\band\s+\d+\s*=\s*\d+|'\s*or\s*'|sleep\s*\(|benchmark\s*\(|"
    r"waitfor\s+delay|cast\s*\(|chr\s*\(|concat\s*\(|information_schema|--\s|/\*.*\*/|;\s*--",
    re.IGNORECASE,
)
XSS_PATTERN = re.compile(
    r"<\s*script|javascript:|on(error|load|mouseover|focus)\s*=|alert\s*\(|document\.cookie|"
    r"<\s*img[^>]+src|<\s*svg|<\s*iframe",
    re.IGNORECASE,
)
UPLOAD_PATTERN = re.compile(r"multipart/form-data|filename\s*=|content-disposition", re.IGNORECASE)
AUTH_PATTERN = re.compile(r"passw(or)?d|passwd|\buser(name)?\s*=|login|authorization:\s*basic", re.IGNORECASE)
TRAVERSAL_PATTERN = re.compile(
    r"\.\./|\.\.\\|/etc/passwd|=https?://|cmd\s*=|\bexec\b|<\?php|%00", re.IGNORECASE,
)
HTTP_REQUEST_PATTERN = re.compile(r"^(get|post|put|head|delete|options|trace|connect|patch)\s+(/|https?://)", re.IGNORECASE)

MAX_FLOWS = 50_000
SRC_WINDOW = 100
DST_WINDOW = 200


def _text(value) -> str:
    s = "" if value is None else str(value).strip()
    return "" if s in EMPTY else s


def decode_payload(value) -> bytes:
    """tcp.payload onaltılık (hex) metindir; çözülemezse boş döner."""
    s = _text(value)
    if len(s) < 2 or len(s) % 2 or not re.fullmatch(r"[0-9a-fA-F]+", s):
        return b""
    try:
        return binascii.unhexlify(s)
    except (binascii.Error, ValueError):
        return b""


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def content_flags(text: str) -> dict:
    return {
        "sql": bool(SQL_PATTERN.search(text)),
        "xss": bool(XSS_PATTERN.search(text)),
        "upload": bool(UPLOAD_PATTERN.search(text)),
        "auth": bool(AUTH_PATTERN.search(text)),
        "traversal": bool(TRAVERSAL_PATTERN.search(text)),
        "http_req": bool(HTTP_REQUEST_PATTERN.search(text)),
    }


FLAG_NAMES = ["sql", "xss", "upload", "auth", "traversal", "http_req"]

FEATURE_NAMES = (
    # paket içeriği
    ["pl_len", "pl_entropy", "pl_printable", "uri_len", "uri_special"]
    + [f"pkt_{f}" for f in FLAG_NAMES]
    # bağlantı durumu (bu paket dahil)
    + ["flow_pkts", "flow_payload_pkts", "flow_mean_len", "flow_max_entropy", "flow_binary_ratio",
       "flow_syn_ratio", "flow_rst_ratio"]
    + [f"flow_{f}" for f in FLAG_NAMES]
    # pencereler
    + ["src_distinct_dports", "src_distinct_dsts", "dst_distinct_srcs"]
)


class StatefulFeatureExtractor:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.flows: OrderedDict = OrderedDict()
        self.src_windows: dict = {}
        self.dst_windows: dict = {}

    @staticmethod
    def _flow_key(src: str, dst: str, sport: str, dport: str, proto: str) -> tuple:
        a, b = (src, sport), (dst, dport)
        return (proto,) + (a + b if a <= b else b + a)  # iki yönlü bağlantı

    def process_packet(self, row: dict) -> dict:
        src, dst = _text(row.get("ip.src_host")), _text(row.get("ip.dst_host"))
        sport, dport = _text(row.get("tcp.srcport")), _text(row.get("tcp.dstport"))
        udp_port = _text(row.get("udp.port"))
        proto = "tcp" if (sport or dport) else ("udp" if udp_port else "other")

        # --- paket içeriği
        payload = decode_payload(row.get("tcp.payload"))
        payload_text = payload.decode("latin-1", errors="ignore")
        uri = unquote_plus(" ".join(filter(None, [
            _text(row.get("http.request.full_uri")), _text(row.get("http.request.uri.query")),
        ])))
        body = _text(row.get("http.file_data"))
        text = " ".join(filter(None, [payload_text, uri, body]))
        flags = content_flags(text) if text else dict.fromkeys(FLAG_NAMES, False)
        printable = (sum(32 <= b < 127 or b in (9, 10, 13) for b in payload) / len(payload)) if payload else 0.0
        ent = entropy(payload)
        is_binary = bool(payload) and printable < 0.6

        # --- bağlantı durumu
        key = self._flow_key(src, dst, sport, dport or udp_port, proto)
        self.last_flow_key = key  # bağlantı düzeyinde değerlendirme ve olay gruplama için
        st = self.flows.pop(key, None) or {
            "pkts": 0, "payload_pkts": 0, "len_sum": 0, "max_entropy": 0.0, "binary": 0,
            "syn": 0, "rst": 0, **dict.fromkeys(FLAG_NAMES, 0),
        }
        st["pkts"] += 1
        if payload:
            st["payload_pkts"] += 1
            st["len_sum"] += len(payload)
            st["max_entropy"] = max(st["max_entropy"], ent)
            st["binary"] += int(is_binary)
        st["syn"] += int(_num(row.get("tcp.connection.syn")) > 0)
        st["rst"] += int(_num(row.get("tcp.connection.rst")) > 0)
        for f in FLAG_NAMES:
            st[f] += int(flags[f])
        self.flows[key] = st
        if len(self.flows) > MAX_FLOWS:
            self.flows.popitem(last=False)

        # --- pencereler
        sw = self.src_windows.setdefault(src, deque(maxlen=SRC_WINDOW))
        sw.append((dst, dport or udp_port))
        dw = self.dst_windows.setdefault(dst, deque(maxlen=DST_WINDOW))
        dw.append(src)

        features = {
            "pl_len": len(payload), "pl_entropy": round(ent, 4), "pl_printable": round(printable, 4),
            "uri_len": len(uri), "uri_special": sum(uri.count(c) for c in "'\"<>;()%"),
            **{f"pkt_{f}": int(flags[f]) for f in FLAG_NAMES},
            "flow_pkts": st["pkts"], "flow_payload_pkts": st["payload_pkts"],
            "flow_mean_len": round(st["len_sum"] / st["payload_pkts"], 2) if st["payload_pkts"] else 0.0,
            "flow_max_entropy": round(st["max_entropy"], 4),
            "flow_binary_ratio": round(st["binary"] / st["payload_pkts"], 4) if st["payload_pkts"] else 0.0,
            "flow_syn_ratio": round(st["syn"] / st["pkts"], 4), "flow_rst_ratio": round(st["rst"] / st["pkts"], 4),
            **{f"flow_{f}": int(st[f] > 0) for f in FLAG_NAMES},
            "src_distinct_dports": len({p for _, p in sw}), "src_distinct_dsts": len({d for d, _ in sw}),
            "dst_distinct_srcs": len(set(dw)),
        }
        return features


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def extract_dataframe(df, group_column: str | None = None, return_flow_ids: bool = False):
    """
    Eğitim için: satırları SIRAYLA işler. group_column verilirse (ör. Attack_type),
    her grup ayrı bir yakalama olduğu için durum grup başında sıfırlanır.
    return_flow_ids=True ise her paketin ait olduğu bağlantının kimliği de döner.
    """
    import pandas as pd

    extractor = StatefulFeatureExtractor()
    records, flow_ids = [], []
    previous_group = object()
    cols = ["ip.src_host", "ip.dst_host", "tcp.srcport", "tcp.dstport", "udp.port", "tcp.payload",
            "http.request.full_uri", "http.request.uri.query", "http.file_data",
            "tcp.connection.syn", "tcp.connection.rst"]
    use = df[cols + ([group_column] if group_column else [])]
    for row in use.itertuples(index=False, name=None):
        rec = dict(zip(use.columns, row))
        if group_column and rec[group_column] != previous_group:
            extractor.reset()
            previous_group = rec[group_column]
        records.append(extractor.process_packet(rec))
        flow_ids.append(f"{previous_group}|{extractor.last_flow_key}")
    features = pd.DataFrame.from_records(records, index=df.index, columns=FEATURE_NAMES)
    if return_flow_ids:
        return features, pd.Series(flow_ids, index=df.index, name="flow_id")
    return features


# ------------------------------------------------------------------ kanıt etiketleri (olay motoru için)
# Eşikler EĞİTİM bölümünde belirlendi: normal paketlerin %99'u bu değerlerin altında kalır (G2).
# Modele GİRMEZ; olay açma kuralı ve analist/LLM açıklaması için sabit etiketlerdir.
EVIDENCE_LABELS = ["icerik_kalibi", "http_istegi", "cok_hedef", "cok_port", "cok_kaynak"]
CONTENT_EVIDENCE = {"icerik_kalibi", "http_istegi"}


def evidence_of(f: dict) -> list[str]:
    out = []
    if f["pkt_sql"] or f["pkt_xss"] or f["pkt_upload"] or f["pkt_auth"] or f["pkt_traversal"]:
        out.append("icerik_kalibi")
    if f["uri_len"] > 0:
        out.append("http_istegi")
    if f["src_distinct_dsts"] >= 3:
        out.append("cok_hedef")
    if f["src_distinct_dports"] > 100:
        out.append("cok_port")
    if f["dst_distinct_srcs"] >= 2:
        out.append("cok_kaynak")
    return out
