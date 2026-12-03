"""
G3.2 testleri: olay motoru (ml/edge/incidents.py) kuralları, yapay paketlerle.

Çalıştırma (backend/ klasöründen):  python tests/test_incidents.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ml" / "edge"))

from incidents import (  # noqa: E402
    NETWORK_TARGET, IncidentEngine, IncidentRule, group_of, protected_ips, target_of,
)

WEB = "192.168.0.128"
ATTACKER = "192.168.0.170"


def pkt(prediction="SQL_injection", family="injection", confidence=0.9, src=ATTACKER, dst=WEB,
        flow="f1", evidence=("icerik_kalibi",)):
    return {"prediction": prediction, "family": family, "confidence": confidence, "flow_id": flow,
            "context": {"src_ip": src, "dst_ip": dst, "dst_port": "80"}, "evidence": list(evidence)}


NORMAL = {"prediction": "Normal", "family": "normal", "confidence": 0.99, "flow_id": "n", "context": {}}


def kinds(events):
    return [k for k, _ in events]


def test_target() -> None:
    protected = protected_ips()
    assert WEB in protected and ATTACKER not in protected, protected
    assert target_of({"src_ip": ATTACKER, "dst_ip": WEB}, protected) == WEB
    # Sunucunun saldırgana yanıtı ve kurbanın saldırgana kendisi bağlandığı arka kapı: hedef yine kurban
    assert target_of({"src_ip": WEB, "dst_ip": ATTACKER}, protected) == WEB
    # Envanter yoksa eski davranış: varış adresi (bu yüzden envanter gerekli)
    assert target_of({"src_ip": WEB, "dst_ip": ATTACKER}) == ATTACKER
    assert target_of({"src_ip": WEB, "dst_ip": "8.8.8.8"}, protected) == WEB      # dışarıya giden yanıt
    assert target_of({"src_ip": "192.168.0.152", "dst_ip": "8.8.8.8"}, protected) == "192.168.0.152"
    assert target_of({"src_ip": None, "dst_ip": None}, protected) == NETWORK_TARGET  # IP'siz (ARP, kayık satır)
    assert target_of({"src_ip": "0.0.0.0", "dst_ip": "224.0.0.1"}, protected) == NETWORK_TARGET
    e = IncidentEngine(IncidentRule(min_packets=1, warmup=0))
    inc = e.process(pkt(src=WEB, dst=ATTACKER), 0)[0][1]
    assert inc.target == WEB, "motor varsayılan olarak envanteri kullanmalı"
    print(f"  hedef seçimi: envanterdeki korunan taraf ({sorted(protected)}); saldırgan hedef olmuyor")


def test_open_group_close() -> None:
    e = IncidentEngine(IncidentRule(window=60, min_packets=3, warmup=0, idle_close=30))
    assert kinds(e.process(pkt(), 0)) == []
    assert kinds(e.process(pkt(), 1)) == []
    ev = e.process(pkt(), 2)
    assert kinds(ev) == ["opened"]
    inc = ev[0][1]
    # Aynı hedefe farklı aileden paket: AYNI olaya eklenir
    assert kinds(e.process(pkt("Port_Scanning", "recon", flow="f2"), 3)) == ["updated"]
    assert inc.packets == 2 and inc.family == "injection" and inc.families["recon"] == 1
    # Başka hedef: ayrı sayaç
    assert kinds(e.process(pkt(dst="192.168.0.101"), 4)) == []
    # 30 sn sessizlik -> kapanır (normal paketle zaman ilerler)
    assert kinds(e.process(NORMAL, 40)) == ["closed"]
    assert inc.status == "closed" and not e.open
    print("  açma (N=3), hedefe göre gruplama (farklı aile aynı olaya), sessizlikte kapanma")


def test_pair_grouping() -> None:
    protected = protected_ips()
    assert group_of({"src_ip": ATTACKER, "dst_ip": WEB}, protected) == (WEB, ATTACKER)
    assert group_of({"src_ip": WEB, "dst_ip": ATTACKER}, protected) == (WEB, ATTACKER)   # yanıt aynı grupta
    assert group_of({"src_ip": "24.1.2.3", "dst_ip": WEB}, protected) == (WEB, "external")
    assert group_of({"src_ip": "6.7.8.9", "dst_ip": WEB}, protected) == (WEB, "external")  # sahte kaynaklar tek grup
    assert group_of({}, protected) == (NETWORK_TARGET, "")
    e = IncidentEngine(IncidentRule(min_packets=2, warmup=0, idle_close=60))
    e.process(pkt(src=ATTACKER), 0)
    first = e.process(pkt(src=ATTACKER), 1)[0][1]
    # Aynı varlığa başka bir iç adresten gelen paketler AYRI olay
    e.process(pkt(src="192.168.0.101", flow="g"), 2)
    second = e.process(pkt(src="192.168.0.101", flow="g"), 3)[0][1]
    assert first.id != second.id and first.target == second.target == WEB
    assert (first.peer, second.peer) == (ATTACKER, "192.168.0.101")
    # Saldırganın sunucudan aldığı yanıt ilk olaya eklenir
    assert e.process(pkt(src=WEB, dst=ATTACKER), 4)[0][1] is first
    print("  gruplama (hedef, karşı taraf): ayrı saldırganlar ayrı olay, yanıtlar aynı olay, dış kaynaklar tek grup")


def test_window_expires() -> None:
    e = IncidentEngine(IncidentRule(window=10, min_packets=3, warmup=0))
    for t in (0, 5, 20):  # üçü 10 sn penceresine sığmıyor
        assert kinds(e.process(pkt(), t)) == []
    print("  pencere dışına düşen paketler sayılmıyor")


def test_warmup_and_preexisting_flows() -> None:
    e = IncidentEngine(IncidentRule(window=60, min_packets=2, warmup=30, idle_close=60))
    e.process(NORMAL, 0)
    for t in (1, 2, 3):  # ısınmada: olay açılmaz; f_old önceden açık sayılır
        assert kinds(e.process(pkt(flow="f_old"), t)) == []
    for t in (40, 41, 42):  # ısınma bitti ama önceden açık bağlantı yine olay AÇAMAZ
        assert kinds(e.process(pkt(flow="f_old"), t)) == []
    e.process(pkt(flow="f_new"), 43)
    ev = e.process(pkt(flow="f_new"), 44)
    assert kinds(ev) == ["opened"]
    # Açık olaya önceden açık bağlantının paketi eklenebilir
    assert kinds(e.process(pkt(flow="f_old"), 45)) == ["updated"]
    print("  ısınmada olay yok; ısınmada görülen bağlantı olay açamaz ama açık olaya eklenir")


def test_evidence_and_confidence() -> None:
    e = IncidentEngine(IncidentRule(min_packets=2, warmup=0, evidence="content"))
    for t in (0, 1, 2):
        assert kinds(e.process(pkt(evidence=("cok_kaynak",)), t)) == []   # pencere kanıtı yetmez
    e.process(pkt(evidence=("http_istegi",)), 3)
    assert kinds(e.process(pkt(evidence=("icerik_kalibi",)), 4)) == ["opened"]
    e2 = IncidentEngine(IncidentRule(min_packets=2, warmup=0, min_confidence=0.8))
    for t in (0, 1, 2):
        assert kinds(e2.process(pkt(confidence=0.5), t)) == []
    print("  içerik kanıtı şartı ve güven eşiği uygulanıyor")


def test_summary_has_no_raw_content() -> None:
    e = IncidentEngine(IncidentRule(min_packets=1, warmup=0))
    p = pkt()
    p["features"] = {"http.referer": "() { :; }; /bin/bash -c 'evil'"}   # olaya taşınmamalı
    inc = e.process(p, 0)[0][1]
    text = str(inc.summary()) + str(inc.samples)
    assert "bin/bash" not in text
    print("  olay özeti ham paket alanlarını taşımıyor")


if __name__ == "__main__":
    for test in (test_target, test_open_group_close, test_pair_grouping, test_window_expires, test_warmup_and_preexisting_flows,
                 test_evidence_and_confidence, test_summary_has_no_raw_content):
        print(test.__name__)
        test()
    print("TÜM TESTLER GEÇTİ")
