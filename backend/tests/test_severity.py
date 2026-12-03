"""
G3.4 testleri: olay önem seviyesi kuralı.

Çalıştırma (backend/ klasöründen):  python tests/test_severity.py
Son bölüm kapalı test senaryosundaki olayların önem dağılımını gösterir (incident_eval.py önbelleği).
"""

import json
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "ml" / "edge"))

from aegis_api.assets import asset_for_endpoint, asset_info  # noqa: E402
from aegis_api.severity import SEVERITY_LEVELS, compute_severity  # noqa: E402


def test_table() -> None:
    cases = [
        # (aile, varlık kritikliği, ortalama güven) -> beklenen
        (("malware", "critical", 0.95), "critical"),   # kritik + 1 -> sınırda kalır
        (("malware", "high", 0.95), "critical"),
        (("malware", "high", 0.60), "high"),           # düşük güven
        (("injection", "high", 0.90), "high"),         # PCS'ye SQL
        (("injection", "critical", 0.90), "critical"),
        (("ddos", "critical", 0.90), "critical"),      # OT'ye sel
        (("ddos", "medium", 0.90), "medium"),
        (("recon", "critical", 0.90), "high"),         # OT'de keşif
        (("recon", "high", 0.90), "medium"),
        (("recon", "low", 0.50), "low"),               # orta -1 -1 -> sınır
        (("mitm", None, 0.90), "high"),                # bilinmeyen varlık: düzeltme yok
    ]
    for (fam, crit, conf), expected in cases:
        level, reasons = compute_severity(fam, crit, conf)
        assert level == expected, (fam, crit, conf, level, reasons)
        assert reasons and all(isinstance(r, str) for r in reasons)
    level, reasons = compute_severity("recon", "low", 0.5)
    assert any("sınırlandı" in r for r in reasons)
    try:
        compute_severity("normal", "high", 0.9)
        raise AssertionError("normal aile için önem hesaplanmamalı")
    except ValueError:
        pass
    print(f"  {len(cases)} durum doğru; gerekçe listesi üretiliyor; 'normal' reddediliyor")


def test_holdout_distribution() -> None:
    import joblib
    import incident_eval as E
    from incidents import IncidentEngine, IncidentRule
    from simulator import load_scenario

    cache = sorted(E.HOLDOUT_PATH.parent.glob(E.HOLDOUT_PATH.stem + ".preds-*.pkl"))
    if not cache:
        print("  (atlandı: önce python ml/edge/incident_eval.py)")
        return
    rule = IncidentRule(**json.loads(E.RULE_PATH.read_text(encoding="utf-8"))["rule"])
    df = load_scenario(E.HOLDOUT_PATH, None)
    engine = IncidentEngine(rule)
    for p, t in zip(joblib.load(cache[-1]), df["sim_time"].values):
        engine.process(p, t)
    engine.finish(0)
    dist = Counter()
    for inc in engine.closed:
        info = asset_info(asset_for_endpoint(inc.target, inc.target_port))
        s = inc.summary()
        level, _ = compute_severity(s["family"], info["criticality"] if info else None, s["mean_confidence"])
        dist[(level, s["family"], info["short"] if info else "?")] += 1
    print(f"  kapalı test: {len(engine.closed)} olay; önem / aile / varlık:")
    for (level, fam, asset), n in sorted(dist.items(), key=lambda kv: -SEVERITY_LEVELS.index(kv[0][0])):
        print(f"    {level:9s} {fam:10s} {asset:6s} {n}")


if __name__ == "__main__":
    for test in (test_table, test_holdout_distribution):
        print(test.__name__)
        test()
    print("TÜM TESTLER GEÇTİ")
