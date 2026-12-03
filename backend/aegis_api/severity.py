"""
Olay önem seviyesi (sürüm 3): deterministik ve açıklanabilir kural, model çıktısı değildir.

    önem = ailenin temel seviyesi
           + varlık kritikliği düzeltmesi   (kritik +1, yüksek 0, orta/düşük -1, bilinmiyor 0)
           - 1 (olayın ortalama model güveni < 0,70 ise)
    sonuç düşük ile kritik arasında sınırlanır.

Aile temel seviyeleri (liman SOC bakışı):
    malware    kritik  arka kapı / fidye yazılımı / parola ele geçirme: sistem kontrolü kaybı
    injection  yüksek  veri sızıntısı veya web uygulamasının ele geçirilmesi
    ddos       yüksek  hizmet kesintisi (liman operasyonu durur)
    mitm       yüksek  trafiğin dinlenmesi / değiştirilmesi
    recon      orta    keşif: henüz zarar yok, saldırının ön adımı

Her sonuçla birlikte Türkçe gerekçe listesi döner; analist ve LLM aynı gerekçeyi görür.
"""

from typing import Optional

SEVERITY_LEVELS = ["low", "medium", "high", "critical"]
SEVERITY_TR = {"low": "Düşük", "medium": "Orta", "high": "Yüksek", "critical": "Kritik"}

FAMILY_BASE = {"malware": "critical", "injection": "high", "ddos": "high", "mitm": "high", "recon": "medium"}
FAMILY_TR = {"malware": "kötü amaçlı yazılım", "injection": "enjeksiyon", "ddos": "DoS/DDoS",
             "mitm": "ortadaki adam", "recon": "keşif"}
CRITICALITY_SHIFT = {"critical": 1, "high": 0, "medium": -1, "low": -1}
LOW_CONFIDENCE_THRESHOLD = 0.70


def compute_severity(family: str, asset_criticality: Optional[str],
                     mean_confidence: Optional[float]) -> tuple[str, list[str]]:
    if family not in FAMILY_BASE:
        raise ValueError(f"Bilinmeyen saldırı ailesi: {family!r}")
    base = FAMILY_BASE[family]
    index = SEVERITY_LEVELS.index(base)
    reasons = [f"{FAMILY_TR[family]} ailesinin temel seviyesi: {SEVERITY_TR[base]}"]

    if asset_criticality in CRITICALITY_SHIFT:
        shift = CRITICALITY_SHIFT[asset_criticality]
        index += shift
        if shift:
            reasons.append(f"varlık kritikliği {SEVERITY_TR[asset_criticality].lower()}: "
                           f"{'bir seviye yükseltildi' if shift > 0 else 'bir seviye düşürüldü'}")
    else:
        reasons.append("varlık bilinmiyor: kritiklik düzeltmesi yapılmadı")

    if mean_confidence is not None and mean_confidence < LOW_CONFIDENCE_THRESHOLD:
        index -= 1
        reasons.append(f"ortalama model güveni düşük ({mean_confidence:.2f} < {LOW_CONFIDENCE_THRESHOLD}): "
                       "bir seviye düşürüldü")

    level = SEVERITY_LEVELS[max(0, min(index, len(SEVERITY_LEVELS) - 1))]
    if SEVERITY_LEVELS.index(level) != index:
        reasons.append("sonuç düşük-kritik aralığında sınırlandı")
    return level, reasons
