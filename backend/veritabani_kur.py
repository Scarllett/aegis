"""
ChromaDB bilgi tabanını tehditler.json (sürüm 3: 5 aile + 14 tür) dosyasından oluşturur.

Çalıştırma (herhangi bir klasörden):
    python backend/veritabani_kur.py

Tekrar çalıştırılabilir: var olan belgeler güncellenir (upsert). Sürüm 3 ayrı bir koleksiyona
yazılır (aegis_bilgi_v3); eski NSL-KDD koleksiyonu (aegis_tehditler) dokunulmadan kalır.
"""

import json
import sys
from pathlib import Path

import chromadb

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from aegis_api.rag import COLLECTION_NAME, document_text, load_knowledge  # noqa: E402

CHROMA_PATH = BASE_DIR / "chroma_db"

client = chromadb.PersistentClient(path=str(CHROMA_PATH))
collection = client.get_or_create_collection(name=COLLECTION_NAME)

docs = load_knowledge()["belgeler"]
collection.upsert(
    ids=[d["id"] for d in docs],
    documents=[document_text(d) for d in docs],
    metadatas=[{"aile": d["aile"], "tur": d["tur"] or "", "seviye": "tur" if d["tur"] else "aile"} for d in docs],
)
print(f"Veritabanı hazır: {collection.count()} belge -> {CHROMA_PATH} (koleksiyon {COLLECTION_NAME})")
