"""
Merkezi yapılandırma. Tüm değerler ortam değişkeniyle değiştirilebilir.

    AEGIS_CORS_ORIGINS   Virgülle ayrılmış izinli frontend adresleri
    AEGIS_LLM_MODEL      Ollama model adı (varsayılan: llama3)
    AEGIS_LLM_TIMEOUT    Tek rapor için saniye cinsinden zaman aşımı
    AEGIS_MAX_ALERTS     Bellekte tutulacak en fazla alarm sayısı
    AEGIS_QUEUE_SIZE     Rapor kuyruğunun kapasitesi
    OLLAMA_HOST          Ollama sunucu adresi (ollama kütüphanesi okur)
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
ML_DIR = PROJECT_DIR / "ml"

CHROMA_PATH = BACKEND_DIR / "chroma_db"
CHROMA_COLLECTION_LEGACY = "aegis_tehditler"  # NSL-KDD (eski); güncel koleksiyon: rag.COLLECTION_NAME
KNOWLEDGE_BASE_PATH = BACKEND_DIR / "tehditler.json"
MODEL_METRICS_PATH = ML_DIR / "models" / "edge" / "metrics.json"
PORT_ASSETS_PATH = PROJECT_DIR / "shared" / "port_assets.json"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "AEGIS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

LLM_MODEL = os.getenv("AEGIS_LLM_MODEL", "llama3")
LLM_TIMEOUT_SECONDS = _env_int("AEGIS_LLM_TIMEOUT", 180)
MAX_ALERTS = _env_int("AEGIS_MAX_ALERTS", 1000)
REPORT_QUEUE_SIZE = _env_int("AEGIS_QUEUE_SIZE", 100)

WS_HEARTBEAT_SECONDS = 20
STATS_BROADCAST_SECONDS = 1.0
TIMELINE_MINUTES = 60

# ml/edge/edge_mapping.py tek doğruluk kaynağıdır; backend aynı türleri ve aileleri kullanır.
EDGE_DIR = ML_DIR / "edge"
if str(EDGE_DIR) not in sys.path:
    sys.path.insert(0, str(EDGE_DIR))

from edge_mapping import CLASSES, FAMILIES, FAMILY_ORDER, TYPE_TO_FAMILY  # noqa: E402
from features import EVIDENCE_LABELS  # noqa: E402

ATTACK_CLASSES = [c for c in CLASSES if c != "Normal"]
ATTACK_FAMILIES = [f for f in FAMILY_ORDER if f != "normal"]
