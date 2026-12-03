"""
G3.5 testleri: bilgi tabanı (5 aile + 14 tür) ve aileye göre getirme.

Çalıştırma (backend/ klasöründen):  python tests/test_rag.py
Önce:                               python veritabani_kur.py
"""

import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from aegis_api.config import ATTACK_CLASSES, ATTACK_FAMILIES, TYPE_TO_FAMILY  # noqa: E402
from aegis_api.rag import NO_CONTEXT, KnowledgeBase, load_knowledge  # noqa: E402


def test_coverage() -> None:
    data = load_knowledge()
    docs = data["belgeler"]
    families = {d["aile"] for d in docs if d["tur"] is None}
    types = {d["tur"] for d in docs if d["tur"]}
    assert families == set(ATTACK_FAMILIES), families
    assert types == set(ATTACK_CLASSES), set(ATTACK_CLASSES) ^ types
    for d in docs:
        if d["tur"]:
            assert TYPE_TO_FAMILY[d["tur"]] == d["aile"], d["id"]
        assert d["mudahale"] and d["aksiyonlar"], d["id"]
    assert len({d["id"] for d in docs}) == len(docs)
    print(f"  {len(families)} aile + {len(types)} tür belgesi; aile-tür tutarlı; "
          f"{len(data['aksiyon_kodlari'])} aksiyon kodu tanımlı")


def _retrieve(kb, family, types):
    return asyncio.run(kb.retrieve(family, types))


def test_retrieval_chroma_and_fallback() -> None:
    kb = KnowledgeBase()
    kb.connect()
    assert kb.status["source"] == "chromadb", kb.status
    text, source, ids, actions = _retrieve(kb, "injection", ["SQL_injection", "XSS", "Normal"])
    assert source == "chromadb" and ids[0] == "aile-injection"
    assert set(ids) == {"aile-injection", "tur-sql-injection", "tur-xss"}, ids
    assert "kaynak_ip_engelle" in actions and "SQL enjeksiyonu" in text
    # Aile dışı tür istense bile başka ailenin belgesi dönmez
    _, _, ids, _ = _retrieve(kb, "recon", ["SQL_injection"])
    assert ids == ["aile-recon"], ids
    # Her aile için en az aile belgesi döner
    for fam in ATTACK_FAMILIES:
        _, src, ids, _ = _retrieve(kb, fam, [])
        assert src == "chromadb" and ids == [f"aile-{fam}"], (fam, ids)
    # ChromaDB yoksa JSON'dan aynı belgeler
    kb.collection = None
    text2, source2, ids2, _ = _retrieve(kb, "injection", ["SQL_injection", "XSS"])
    assert source2 == "json_fallback" and set(ids2) == {"aile-injection", "tur-sql-injection", "tur-xss"}
    kb.docs = {}
    assert _retrieve(kb, "ddos", ["DDoS_UDP"])[0] == NO_CONTEXT
    print("  ChromaDB: aile + tür belgeleri, aile filtresi çalışıyor; yedek JSON aynı sonucu veriyor")


if __name__ == "__main__":
    for test in (test_coverage, test_retrieval_chroma_and_fallback):
        print(test.__name__)
        test()
    print("TÜM TESTLER GEÇTİ")
