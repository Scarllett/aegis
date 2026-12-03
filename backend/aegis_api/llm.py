"""
Ollama / Llama 3 ile olay başına Türkçe müdahale raporu (sürüm 3, yerel model; veri dışarı çıkmaz).

Güvenlik (prompt enjeksiyonu): prompt'a yalnızca olay KAYDINDAKİ doğrulanmış değerler girer
(incident_view.py). Her alan ayrıca burada izin listesinden veya biçim denetiminden geçer; geçmeyen
değer "Bilinmiyor" yazılır. Ham paket içeriği (URI, payload, referer) hiçbir zaman prompt'a girmez.

Rapor biçimi (modelden istenen):
    ÖZET: ...
    ADIMLAR:
    1. ...
    AKSİYONLAR: kod1, kod2
Aksiyon kodları yalnızca bilgi tabanının bu olay için önerdiği kodlardan seçilebilir; model
listede olmayan bir kod yazarsa yok sayılır (parse_report). Aksiyonlar UYGULANMAZ: analist
onayı ve simüle güvenlik duvarı sonraki aşamadadır (B).
"""

import asyncio
import ipaddress
import logging
import re

import ollama

from .config import CLASSES, EVIDENCE_LABELS, FAMILY_ORDER, LLM_MODEL, LLM_TIMEOUT_SECONDS
from .severity import SEVERITY_TR

logger = logging.getLogger("aegis.llm")

UNKNOWN = "Bilinmiyor"
EVIDENCE_TR = {
    "icerik_kalibi": "paket içeriğinde saldırı kalıbı (SQL/betik/dosya yükleme/parola/dizin geçişi)",
    "http_istegi": "HTTP isteği",
    "cok_hedef": "kaynak çok sayıda hedefe bağlanıyor",
    "cok_port": "kaynak çok sayıda porta bağlanıyor",
    "cok_kaynak": "hedefe çok sayıda kaynak bağlanıyor",
}
assert set(EVIDENCE_TR) == set(EVIDENCE_LABELS)
SECTION_RE = re.compile(r"^\s*\**\s*(ÖZET|OZET|ADIMLAR|AKSİYONLAR|AKSIYONLAR)\s*\**\s*:\s*(.*)$", re.IGNORECASE)
CODE_RE = re.compile(r"[a-z_]+")


def _ip(value) -> str:
    if value in ("network", "external"):
        return {"network": "IP'siz ağ trafiği", "external": "dış adresler (sahte kaynak olabilir)"}[value]
    try:
        return str(ipaddress.ip_address(str(value)))
    except ValueError:
        return UNKNOWN


def _port(value) -> str:
    return str(value) if value is not None and str(value).isdigit() and int(value) <= 65535 else UNKNOWN


def _number(value, digits: int = 0) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "?"


def build_prompt(record: dict, rag_context: str, actions: dict[str, str]) -> str:
    """actions: bu olay için izin verilen aksiyon kodu -> Türkçe açıklama."""
    family = record["family"] if record.get("family") in FAMILY_ORDER else None
    types = ", ".join(t for t in record.get("types_ranked", []) if t in CLASSES) or UNKNOWN
    evidence = [EVIDENCE_TR[e] for e in record.get("evidence", {}) if e in EVIDENCE_TR]
    asset = record.get("asset") or {}
    asset_text = f"{asset['name']} ({asset['zone']}, kritiklik: {SEVERITY_TR.get(asset['criticality'], UNKNOWN)})" \
        if asset else "Envanterde olmayan varlık"
    severity = SEVERITY_TR.get(record.get("severity"), UNKNOWN)
    reasons = "; ".join(record.get("severity_reasons", [])) or UNKNOWN
    action_lines = "\n".join(f"- {code}: {label}" for code, label in actions.items()) or "- (öneri yok)"

    return f"""Sen bir liman güvenlik operasyon merkezinde (SOC) çalışan kıdemli bir siber güvenlik analistisin.
Aşağıdaki olayı incele ve Türkçe, kısa bir müdahale raporu yaz. Yalnızca verilen bilgileri kullan;
burada olmayan IP adresi, sistem adı veya araç uydurma.

OLAY BİLGİLERİ
- Saldırı ailesi: {record.get('family_label', UNKNOWN) if family else UNKNOWN}
- Tespit edilen saldırı türleri (en sıktan aza): {types}
- Hedef varlık: {asset_text}
- Hedef adres ve port: {_ip(record.get('target'))} / {_port(record.get('target_port'))}
- Karşı taraf (olası saldırgan): {_ip(record.get('peer') or 'network')}
- Paket sayısı: {_number(record.get('packets'))}, süre: {_number(record.get('duration'), 1)} sn, ortalama model güveni: {_number(record.get('mean_confidence'), 2)}
- Gözlenen kanıtlar: {'; '.join(evidence) if evidence else 'yok (karar model tahminine dayanıyor)'}
- Önem seviyesi: {severity} (gerekçe: {reasons})

KURUMSAL BİLGİ TABANI
{rag_context}

SEÇİLEBİLECEK AKSİYONLAR (yalnızca bu kodlar)
{action_lines}

Yanıtı TAM olarak şu biçimde ver. Yalnızca Türkçe yaz; giriş cümlesi, çeviri veya ek bölüm ekleme.
ÖZET: (2-3 cümle: ne oluyor, hangi varlık etkileniyor, neden önemli)
ADIMLAR:
1. (somut müdahale adımı)
2. (somut müdahale adımı)
3. (somut müdahale adımı; toplam 3-5 adım)
AKSİYONLAR: (yukarıdaki listeden en uygun 1-3 kod, virgülle ayrılmış)"""


def parse_report(text: str, allowed: set[str]) -> dict:
    """Model çıktısını bölümlerine ayırır; aksiyon kodlarını izin listesiyle süzer."""
    sections = {"ozet": [], "adimlar": [], "aksiyonlar": []}
    current = None
    for line in text.splitlines():
        m = SECTION_RE.match(line)
        if m:
            name = m.group(1).upper().replace("İ", "I").replace("Ö", "O")
            key = {"OZET": "ozet", "ADIMLAR": "adimlar", "AKSIYONLAR": "aksiyonlar"}[name]
            if sections[key]:  # bölüm ikinci kez geldi (ör. modelin eklediği tekrar): yok say
                current = None
                continue
            current = key
            if m.group(2).strip():
                sections[current].append(m.group(2).strip())
                if current == "aksiyonlar":  # aksiyonlar tek satırdır; sonrası rapora ait değil
                    current = None
        elif current and line.strip():
            sections[current].append(line.strip())
            if current == "aksiyonlar":
                current = None
        elif current == "aksiyonlar":
            continue
    proposed = CODE_RE.findall(" ".join(sections["aksiyonlar"]).lower())
    chosen = [c for c in dict.fromkeys(proposed) if c in allowed]
    steps = [re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", s) for s in sections["adimlar"]]
    return {
        "summary": " ".join(sections["ozet"]) or None,
        "steps": [s for s in steps if s],
        "actions": chosen,
        "rejected_actions": [c for c in dict.fromkeys(proposed) if c not in allowed],
        "format_ok": bool(sections["ozet"] and steps and chosen),
    }


class ReportGenerator:
    def __init__(self) -> None:
        self.client = ollama.AsyncClient()
        self.model = LLM_MODEL

    async def generate(self, prompt: str) -> str:
        response = await asyncio.wait_for(
            self.client.chat(model=self.model, messages=[{"role": "user", "content": prompt}],
                             options={"temperature": 0.2}),
            timeout=LLM_TIMEOUT_SECONDS,
        )
        content = response["message"]["content"]
        if not content or not content.strip():
            raise RuntimeError("Model boş yanıt döndürdü.")
        return content.strip()

    async def health(self) -> dict:
        try:
            result = await asyncio.wait_for(self.client.list(), timeout=3)
            models = result.get("models", []) if isinstance(result, dict) else result.models
            names = []
            for m in models:
                name = (m.get("model") or m.get("name")) if isinstance(m, dict) else (
                    getattr(m, "model", None) or getattr(m, "name", None)
                )
                if name:
                    names.append(name)
            available = any(n.split(":")[0] == self.model.split(":")[0] for n in names)
            return {
                "status": "ok" if available else "degraded",
                "model": self.model,
                "model_available": available,
                **({} if available else {"error": f"'{self.model}' modeli yüklü değil: ollama pull {self.model}"}),
            }
        except Exception as exc:
            return {
                "status": "down",
                "model": self.model,
                "model_available": False,
                "error": f"Ollama'ya ulaşılamıyor ({type(exc).__name__}). 'ollama serve' çalışıyor mu?",
            }
