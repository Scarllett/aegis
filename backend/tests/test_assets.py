"""
G3.3 testleri: olay hedefi (IP + port) -> liman varlığı eşlemesi.

Çalıştırma (backend/ klasöründen):  python tests/test_assets.py
Son bölüm değerlendirme senaryosundaki olayların eşleme kapsamını ölçer (incident_eval.py önbelleği).
"""

import json
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "ml" / "edge"))

from aegis_api.assets import ASSET_BY_ID, ENDPOINT_RULES, asset_for_endpoint, asset_info  # noqa: E402
from incidents import IncidentEngine, IncidentRule  # noqa: E402


def test_rules() -> None:
    assert ENDPOINT_RULES, "edge_endpoints okunamadı"
    cases = {
        ("192.168.0.128", "1883"): "ot",
        ("192.168.0.128", "80"): "pcs",
        ("192.168.0.128", "443"): "pcs",
        ("192.168.0.128", "47924"): "ot",      # aynı makinenin diğer portları
        ("192.168.0.128", None): "ot",
        ("192.168.0.170", "4321"): None,       # test ortamının saldırgan makinesi: varlık değil
        ("192.168.0.101", "50000"): "ot",
        ("network", None): "network",
        ("10.0.0.5", "80"): None,              # bilinmeyen iç adres
    }
    for (ip, port), expected in cases.items():
        assert asset_for_endpoint(ip, port) == expected, (ip, port, asset_for_endpoint(ip, port))
    info = asset_info("pcs")
    assert set(info) == {"id", "name", "short", "zone", "criticality"} and info["criticality"] == "high"
    assert asset_info(None) is None and asset_info("yok") is None
    # Frontend her varlıkta 'services' listesi bekler (portAssets.js flatMap)
    assert all(isinstance(a.get("services"), list) for a in ASSET_BY_ID.values())
    print(f"  {len(cases)} adres kuralı doğru; {len(ASSET_BY_ID)} varlık, hepsinde 'services' listesi var")


def test_target_port_on_replies() -> None:
    """Sunucudan saldırgana dönen yanıtlarda hedef portu kaynak portudur."""
    e = IncidentEngine(IncidentRule(min_packets=1, warmup=0))
    reply = {"prediction": "SQL_injection", "family": "injection", "confidence": 0.9, "flow_id": "f",
             "context": {"src_ip": "192.168.0.128", "dst_ip": "8.8.8.8", "src_port": "80", "dst_port": "51000"}}
    inc = e.process(reply, 0)[0][1]
    assert inc.target == "192.168.0.128" and inc.target_port == "80"
    assert asset_for_endpoint(inc.target, inc.target_port) == "pcs"
    print("  yanıt paketlerinde hedef portu doğru (80 -> PCS)")


def test_scenario_coverage() -> None:
    import joblib
    import incident_eval as E
    from simulator import load_scenario

    rule = IncidentRule(**json.loads(E.RULE_PATH.read_text(encoding="utf-8"))["rule"])
    cache = sorted(E.EVAL_PATH.parent.glob(E.EVAL_PATH.stem + ".preds-*.pkl"))
    if not cache:
        print("  (atlandı: önce python ml/edge/incident_eval.py)")
        return
    preds = joblib.load(cache[-1])
    df = load_scenario(E.EVAL_PATH, None)
    engine = IncidentEngine(rule)
    for p, t in zip(preds, df["sim_time"].values):
        engine.process(p, t)
    engine.finish(0)
    by_asset = Counter((asset_for_endpoint(i.target, i.target_port) or "EŞLEŞMEDİ", i.family) for i in engine.closed)
    unmapped = sum(v for (a, _), v in by_asset.items() if a == "EŞLEŞMEDİ")
    print(f"  değerlendirme senaryosu: {len(engine.closed)} olay, eşleşmeyen {unmapped}")
    for (asset, fam), n in sorted(by_asset.items()):
        print(f"    {asset:10s} {fam:10s} {n}")
    # Eşleşmeyen olay olabilir (envanterde olmayan iç adres, ör. 192.168.0.152); olay yine açılır.
    # Envanterdeki bir adres ise eşleşmemesi hatadır.
    for inc in engine.closed:
        if asset_for_endpoint(inc.target, inc.target_port) is None:
            assert inc.target not in engine.protected and inc.target != "network", inc.target
            print(f"    eşleşmeyen hedef: {inc.target} (envanterde yok)")


if __name__ == "__main__":
    for test in (test_rules, test_target_port_on_replies, test_scenario_coverage):
        print(test.__name__)
        test()
    print("TÜM TESTLER GEÇTİ")
