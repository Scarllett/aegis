"""
NSL-KDD saldırı etiketlerini 5 ana kategoriye eşler.

Bu modül tek doğruluk kaynağıdır: eğitim (main.py), tahmin (predict.py)
ve ileride backend aynı eşlemeyi kullanır.

Kategoriler (Tavallaee vd., 2009 standart NSL-KDD sınıflandırması):
    Normal, DoS, Probe, R2L, U2R
"""

# Sınıf sırası modelin çıktı indeksini belirler. DEĞİŞTİRMEYİN;
# değiştirilirse model yeniden eğitilmelidir.
CLASSES = ["Normal", "DoS", "Probe", "R2L", "U2R"]

ATTACK_CATEGORY = {
    "normal": "Normal",

    # DoS — Hizmet aksatma
    "back": "DoS", "land": "DoS", "neptune": "DoS", "pod": "DoS",
    "smurf": "DoS", "teardrop": "DoS", "apache2": "DoS", "mailbomb": "DoS",
    "processtable": "DoS", "udpstorm": "DoS",

    # Probe — Tarama / keşif
    "ipsweep": "Probe", "nmap": "Probe", "portsweep": "Probe",
    "satan": "Probe", "mscan": "Probe", "saint": "Probe",

    # R2L — Uzaktan yerele yetkisiz erişim
    "ftp_write": "R2L", "guess_passwd": "R2L", "imap": "R2L",
    "multihop": "R2L", "phf": "R2L", "spy": "R2L", "warezclient": "R2L",
    "warezmaster": "R2L", "named": "R2L", "sendmail": "R2L",
    "snmpgetattack": "R2L", "snmpguess": "R2L", "worm": "R2L",
    "xlock": "R2L", "xsnoop": "R2L",

    # U2R — Yetki yükseltme
    "buffer_overflow": "U2R", "loadmodule": "U2R", "perl": "U2R",
    "rootkit": "U2R", "ps": "U2R", "sqlattack": "U2R", "xterm": "U2R",
    "httptunnel": "U2R",
}

# 41 NSL-KDD özelliği (etiket ve zorluk hariç)
FEATURE_COLUMNS = [
    "duration", "protocol_type", "service", "flag", "src_bytes",
    "dst_bytes", "land", "wrong_fragment", "urgent", "hot",
    "num_failed_logins", "logged_in", "num_compromised",
    "root_shell", "su_attempted", "num_root", "num_file_creations",
    "num_shells", "num_access_files", "num_outbound_cmds",
    "is_host_login", "is_guest_login", "count", "srv_count",
    "serror_rate", "srv_serror_rate", "rerror_rate",
    "srv_rerror_rate", "same_srv_rate", "diff_srv_rate",
    "srv_diff_host_rate", "dst_host_count", "dst_host_srv_count",
    "dst_host_same_srv_rate", "dst_host_diff_srv_rate",
    "dst_host_same_src_port_rate", "dst_host_srv_diff_host_rate",
    "dst_host_serror_rate", "dst_host_srv_serror_rate",
    "dst_host_rerror_rate", "dst_host_srv_rerror_rate",
]

# Ham veri dosyasındaki tüm sütunlar
ALL_COLUMNS = FEATURE_COLUMNS + ["label", "difficulty"]

CATEGORICAL_COLUMNS = ["protocol_type", "service", "flag"]


def to_category(label: str) -> str:
    """Ham NSL-KDD etiketini ('neptune' vb.) ana kategoriye çevirir."""
    key = str(label).strip().lower()
    if key not in ATTACK_CATEGORY:
        raise ValueError(f"Bilinmeyen NSL-KDD etiketi: {label!r}")
    return ATTACK_CATEGORY[key]
