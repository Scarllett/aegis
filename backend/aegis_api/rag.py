"""
RAG (sürüm 3): olayın ailesine ve türlerine göre ChromaDB'den müdahale bilgisi getirir.

Bir olay için bağlam = ailenin genel belgesi + olaydaki en sık türlerin belgeleri.
  * ChromaDB'de aile ve tür meta veri filtresiyle sorgulanır (aile dışı belge dönmez).
  * ChromaDB erişilemezse tehditler.json doğrudan okunur; rapor üretimi durmaz.
Bilgi tabanı bizim yazdığımız güvenilir içeriktir; paket içeriği bu bağlama girmez.
"""

import asyncio
import json
import logging
from typing import Optional

from .config import CHROMA_PATH, KNOWLEDGE_BASE_PATH

logger = logging.getLogger("aegis.rag")

COLLECTION_NAME = "aegis_bilgi_v3"
MAX_TYPE_DOCS = 2
NO_CONTEXT = "Bilgi tabanında bu saldırı ailesine özel bilgi bulunamadı."


def load_knowledge() -> dict:
    data = json.loads(KNOWLEDGE_BASE_PATH.read_text(encoding="utf-8"))
    if data.get("version") != 3:
        raise ValueError("tehditler.json sürüm 3 değil (eski NSL-KDD biçimi?).")
    codes = set(data["aksiyon_kodlari"])
    for d in data["belgeler"]:
        unknown = set(d["aksiyonlar"]) - codes
        if unknown:
            raise ValueError(f"{d['id']}: tanımsız aksiyon kodu {unknown}")
    return data


def document_text(d: dict) -> str:
    parts = [f"{d['baslik']}. {d['aciklama']}"]
    if d["belirtiler"]:
        parts.append("Belirtiler: " + "; ".join(d["belirtiler"]) + ".")
    parts.append("Müdahale: " + " ".join(d["mudahale"]))
    if d["mitre"]:
        parts.append("MITRE ATT&CK: " + ", ".join(d["mitre"]) + ".")
    return " ".join(parts)


class KnowledgeBase:
    def __init__(self) -> None:
        self.collection = None
        self.error: Optional[str] = None
        self.docs: dict[str, dict] = {}
        self.action_codes: dict[str, str] = {}

    def connect(self) -> None:
        try:
            data = load_knowledge()
            self.docs = {d["id"]: d for d in data["belgeler"]}
            self.action_codes = data["aksiyon_kodlari"]
        except Exception as exc:
            logger.error("tehditler.json okunamadı: %s", exc)
        try:
            import chromadb

            client = chromadb.PersistentClient(path=str(CHROMA_PATH))
            self.collection = client.get_collection(name=COLLECTION_NAME)
            self.error = None
            logger.info("ChromaDB bağlandı: %d belge (%s)", self.collection.count(), COLLECTION_NAME)
        except Exception as exc:
            self.collection = None
            self.error = f"{type(exc).__name__}: {exc}"
            logger.warning("ChromaDB kullanılamıyor (%s). 'python backend/veritabani_kur.py' çalıştırın. "
                           "Geçici olarak tehditler.json kullanılacak.", self.error)

    @property
    def status(self) -> dict:
        if self.collection is not None:
            return {"status": "ok", "source": "chromadb", "collection": COLLECTION_NAME,
                    "documents": self.collection.count()}
        return {"status": "degraded", "source": "json_fallback", "documents": len(self.docs), "error": self.error}

    def _from_json(self, family: str, types: list[str]) -> list[dict]:
        picked = [d for d in self.docs.values() if d["aile"] == family and d["tur"] is None]
        picked += [d for t in types[:MAX_TYPE_DOCS] for d in self.docs.values()
                   if d["aile"] == family and d["tur"] == t]
        return picked

    def _from_chroma(self, family: str, types: list[str]) -> list[dict]:
        ids = []
        res = self.collection.get(where={"$and": [{"aile": family}, {"seviye": "aile"}]})
        ids += res.get("ids") or []
        if types:
            res = self.collection.query(
                query_texts=[" ".join(types[:MAX_TYPE_DOCS]) + " saldırısı müdahale adımları"],
                n_results=MAX_TYPE_DOCS,
                where={"$and": [{"aile": family}, {"tur": {"$in": types[:MAX_TYPE_DOCS]}}]},
            )
            ids += (res.get("ids") or [[]])[0]
        return [self.docs[i] for i in dict.fromkeys(ids) if i in self.docs]

    async def retrieve(self, family: str, types: list[str]) -> tuple[str, str, list[str], list[str]]:
        """
        (bağlam metni, kaynak, belge kimlikleri, önerilen aksiyon kodları) döndürür.
        types: olaydaki türler, en sıktan aza. Kaynak: chromadb | json_fallback | none.
        """
        types = [t for t in types if t != "Normal"]
        picked, source = [], "none"
        if self.collection is not None:
            try:
                picked = await asyncio.to_thread(self._from_chroma, family, types)
                source = "chromadb" if picked else "none"
            except Exception as exc:
                logger.warning("ChromaDB sorgusu başarısız: %s", exc)
        if not picked and self.docs:
            picked = self._from_json(family, types)
            source = "json_fallback" if picked else "none"
        if not picked:
            return NO_CONTEXT, "none", [], []
        actions = list(dict.fromkeys(a for d in picked for a in d["aksiyonlar"]))
        return "\n".join(document_text(d) for d in picked), source, [d["id"] for d in picked], actions
