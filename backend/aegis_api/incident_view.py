"""
Olay motorunun Incident nesnesini backend'in olay KAYDINA dönüştürür: özet + varlık + önem.

Kayıt, prompt'a (llm.py), API'ye ve panele giden tek biçimdir. Yalnızca doğrulanmış ve
sabit değerler içerir: IP'ler şemada doğrulanmış, tür/aile/kanıt izin listesinden, varlık
bilgisi katalogdan. Ham paket içeriği hiçbir zaman kayda girmez.
"""

from datetime import datetime, timezone

from .assets import asset_for_endpoint, asset_info, endpoint_role
from .config import FAMILIES
from .severity import compute_severity


def _iso(epoch) -> "str | None":
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat() if epoch is not None else None


def incident_record(inc) -> dict:
    """Backend olay motoruna zamanı Unix saniyesi olarak verir; burada ISO-8601'e çevrilir."""
    s = inc.summary()
    s.update({k + "_iso": _iso(s[k]) for k in ("opened_at", "last_seen", "closed_at")})
    s["samples"] = list(inc.samples)
    asset = asset_info(asset_for_endpoint(inc.target, inc.target_port))
    severity, reasons = compute_severity(s["family"], asset["criticality"] if asset else None, s["mean_confidence"])
    types = sorted(s["types"].items(), key=lambda kv: -kv[1])
    return {
        **s,
        "family_label": FAMILIES[s["family"]]["label"],
        "types_ranked": [t for t, _ in types],
        "asset": asset,
        "asset_role": endpoint_role(inc.target, inc.target_port),
        "severity": severity,
        "severity_reasons": reasons,
    }


LIST_FIELDS = ("id", "status", "family", "family_label", "types_ranked", "target", "target_port", "peer",
               "asset", "severity", "packets", "mean_confidence", "opened_at_iso", "last_seen_iso",
               "closed_at_iso", "duration")


def incident_summary(record: dict) -> dict:
    """Liste ve canlı akış için hafif görünüm (örnek paketler ve rapor metni hariç)."""
    report = record.get("report") or {}
    return {**{k: record.get(k) for k in LIST_FIELDS},
            "report": {k: report.get(k) for k in ("status", "actions", "format_ok", "error", "duration_ms")}}
