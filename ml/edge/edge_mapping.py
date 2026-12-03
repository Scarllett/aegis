"""
Edge-IIoTset için tek doğruluk kaynağı: saldırı türleri, aileler ve alan politikası.

Kaynak: Ferrag ve ark., "Edge-IIoTset", IEEE Access 2022 (beş tehdit ailesi).
Eğitim (train.py), tahmin ve ileride backend bu dosyayı kullanır.
"""

# Sınıf sırası modelin çıktı indeksidir. DEĞİŞTİRMEYİN (değişirse yeniden eğitin).
CLASSES = [
    "Normal",
    "DDoS_UDP", "DDoS_ICMP", "DDoS_TCP", "DDoS_HTTP",
    "Port_Scanning", "Fingerprinting", "Vulnerability_scanner",
    "MITM",
    "SQL_injection", "XSS", "Uploading",
    "Ransomware", "Backdoor", "Password",
]

# Saldırı ailesi -> ajan (sonraki aşamada her aileye bir ajan atanacak)
FAMILIES = {
    "normal":    {"label": "Normal",                 "types": ["Normal"]},
    "ddos":      {"label": "DoS/DDoS",               "types": ["DDoS_UDP", "DDoS_ICMP", "DDoS_TCP", "DDoS_HTTP"]},
    "recon":     {"label": "Keşif",                  "types": ["Port_Scanning", "Fingerprinting", "Vulnerability_scanner"]},
    "mitm":      {"label": "Ortadaki Adam (MITM)",   "types": ["MITM"]},
    "injection": {"label": "Enjeksiyon",             "types": ["SQL_injection", "XSS", "Uploading"]},
    "malware":   {"label": "Kötü Amaçlı Yazılım",    "types": ["Ransomware", "Backdoor", "Password"]},
}
FAMILY_ORDER = ["normal", "ddos", "recon", "mitm", "injection", "malware"]
TYPE_TO_FAMILY = {t: fam for fam, meta in FAMILIES.items() for t in meta["types"]}

LABEL_COLUMNS = ["Attack_label", "Attack_type"]

# Ağ bağlamı: modele GİRMEZ, ajanlara bilgi olarak taşınır.
CONTEXT_COLUMNS = ["frame.time", "ip.src_host", "ip.dst_host", "tcp.srcport", "tcp.dstport", "udp.port"]

# Yazarların çıkardığı alanlar (kimlik, zaman, ham içerik). README "Step 4".
AUTHORS_DROP = [
    "frame.time", "ip.src_host", "ip.dst_host", "arp.src.proto_ipv4", "arp.dst.proto_ipv4",
    "http.file_data", "http.request.full_uri", "icmp.transmit_timestamp",
    "http.request.uri.query", "tcp.options", "tcp.payload", "tcp.srcport",
    "tcp.dstport", "udp.port", "mqtt.msg",
]

# "Sıkı" politika: ek olarak oturum/kimlik benzeri sayaçlar ve sağlama toplamları.
# Bunlar saldırının davranışını değil, o yakalama oturumunu tanımlar
# (ör. ham sıra numarası, akış numarası) ve modeli ezberlemeye iter.
STRICT_EXTRA_DROP = [
    "tcp.checksum", "icmp.checksum", "tcp.ack_raw", "tcp.seq", "tcp.ack",
    "udp.stream", "icmp.seq_le", "dns.qry.name", "mbtcp.trans_id",
]

CATEGORICAL_COLUMNS = [
    "http.request.method", "http.referer", "http.request.version",
    "dns.qry.name.len", "mqtt.conack.flags", "mqtt.protoname", "mqtt.topic",
]

FEATURE_POLICIES = {
    "strict": AUTHORS_DROP + STRICT_EXTRA_DROP,
    "authors": AUTHORS_DROP,
}


def family_of(attack_type: str) -> str:
    if attack_type not in TYPE_TO_FAMILY:
        raise ValueError(f"Bilinmeyen Edge-IIoTset saldırı türü: {attack_type!r}")
    return TYPE_TO_FAMILY[attack_type]
