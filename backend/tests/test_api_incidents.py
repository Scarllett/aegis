"""
G3.7 testleri: paket -> olay motoru -> olay kaydı -> rapor -> API ve WebSocket (uçtan uca).

Çalıştırma (backend/ klasöründen):  python tests/test_api_incidents.py
Kapalı test senaryosunun ilk paketleri gönderilir. Backend'in saati senaryo zamanına bağlanır
(paketler testte saniyede binlerce gönderilir). Llama yerine sahte model kullanılır.
Beklenen: backend'in açtığı olaylar, aynı paketlerle kuru çalıştırmadaki olaylarla AYNI.
"""

import json
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "ml" / "edge"))

from fastapi.testclient import TestClient  # noqa: E402

from aegis_api.main import app  # noqa: E402

N_PACKETS = 8000  # ~6,7 dk senaryo zamanı


class Clock:
    t = 0.0

    def __call__(self) -> float:
        return self.t


class FakeGenerator:
    model = "sahte"

    async def generate(self, prompt: str) -> str:
        return "ÖZET: deneme.\nADIMLAR:\n1. adım\nAKSİYONLAR: kaynak_ip_engelle, izlemeyi_artir, varligi_izole_et"

    async def health(self) -> dict:
        return {"status": "ok", "model": "sahte"}


def scenario():
    import joblib
    import incident_eval as E
    from simulator import load_scenario, packet_fields

    df = load_scenario(E.HOLDOUT_PATH, N_PACKETS)
    preds = joblib.load(sorted(E.HOLDOUT_PATH.parent.glob(E.HOLDOUT_PATH.stem + ".preds-*.pkl"))[-1])[:N_PACKETS]
    rows = df.to_dict("records")
    payloads = [{"features": packet_fields(r), "prediction": p["prediction"], "family": p["family"],
                 "confidence": p["confidence"], "probabilities": p["probabilities"], "actual_label": r["Attack_type"],
                 "model_version": p["model_version"], "context": p["context"], "flow_id": p["flow_id"],
                 "evidence": p["evidence"]} for r, p in zip(rows, preds)]
    return df["sim_time"].values, preds, payloads, json.loads(E.RULE_PATH.read_text(encoding="utf-8"))["rule"]


def offline_incidents(times, preds, rule):
    from incidents import IncidentEngine, IncidentRule

    e = IncidentEngine(IncidentRule(**rule))
    for p, t in zip(preds, times):
        e.process(p, t)
    return {i.id: i for i in [*e.closed, *e.open.values()]}


def main() -> None:
    times, preds, payloads, rule = scenario()
    expected = offline_incidents(times, preds, rule)
    clock = Clock()
    app.state.clock = clock
    with TestClient(app) as client:
        state = app.state.aegis
        state.generator = state.worker.generator = FakeGenerator()
        with client.websocket_connect("/ws/events") as ws:
            assert ws.receive_json()["type"] == "hello"
            started = time.time()
            for t, p in zip(times, payloads):
                clock.t = float(t)
                r = client.post("/api/alert", json=p)
                assert r.status_code in (200, 202), r.text[:200]
            rate = len(payloads) / (time.time() - started)
            # Son açık olayları kapatmak için saati ilerlet ve boş döngünün çalışmasını bekle
            clock.t = float(times[-1]) + 3600
            deadline = time.time() + 20
            while time.time() < deadline:
                listing = client.get("/api/incidents", params={"limit": 500}).json()
                if all(i["status"] == "closed" and i["report"]["status"] == "ready" for i in listing["items"]):
                    break
                time.sleep(0.3)

        print(f"  {len(payloads)} paket gönderildi ({rate:.0f} paket/sn işlendi)")
        got = {i["id"]: i for i in listing["items"]}
        assert set(got) == set(expected), (sorted(set(got) ^ set(expected)))[:5]
        for iid, inc in expected.items():
            g = got[iid]
            assert (g["family"], g["target"], g["peer"], g["packets"]) == (inc.family, inc.target, inc.peer, inc.packets), iid
        print(f"  backend {len(got)} olay açtı; kuru çalıştırmayla aynı (kimlik, aile, hedef, karşı taraf, paket sayısı)")

        assert all(i["status"] == "closed" for i in got.values()), "boşta kalan olaylar kapanmadı"
        assert all(i["report"]["status"] == "ready" for i in got.values()), [i["report"] for i in got.values()][:3]
        one = client.get(f"/api/incidents/{next(iter(got))}").json()
        assert one["report"]["actions"] and set(one["report"]["actions"]) <= set(one["report"]["allowed_actions"])
        assert one["samples"] and one["severity_reasons"] and one["opened_at_iso"]
        print("  tüm olaylar kapandı ve raporlandı; detayda örnek paketler, önem gerekçesi, izinli aksiyonlar var")

        fam = one["family"]
        filtered = client.get("/api/incidents", params={"family": fam}).json()
        assert filtered["total"] == sum(i["family"] == fam for i in got.values())
        assert client.get("/api/incidents", params={"family": "DoS"}).status_code == 422
        assert client.get("/api/incidents/yok").status_code == 404
        st = client.get("/api/stats").json()
        assert st["incidents"]["total"] == len(got) and st["traffic"]["packets"]["total"] == len(payloads)
        h = client.get("/api/health").json()
        assert h["components"]["incident_engine"]["rule"] == rule
        print(f"  filtreler, 404/422, istatistik ve health çalışıyor; dağılım {st['incidents']['by_family']}")


def test_websocket_events() -> None:
    """Az sayıda paketle WebSocket olay türlerini doğrular."""
    clock = Clock()
    app.state.clock = clock
    base = {"features": {}, "prediction": "SQL_injection", "family": "injection", "confidence": 0.95,
            "context": {"src_ip": "192.168.0.170", "dst_ip": "192.168.0.128", "dst_port": "80"},
            "flow_id": "f", "evidence": ["icerik_kalibi"]}
    with TestClient(app) as client:
        state = app.state.aegis
        state.generator = state.worker.generator = FakeGenerator()
        with client.websocket_connect("/ws/events") as ws:
            ws.receive_json()
            n = state.rule.min_packets
            for i in range(n + 3):
                clock.t = 1000 + i * 0.1
                client.post("/api/alert", json=base)
            clock.t = 5000
            seen = []
            deadline = time.time() + 10
            while time.time() < deadline and not {"incident.created", "incident.closed", "report.updated"} <= set(seen):
                seen.append(ws.receive_json()["type"])
    assert {"incident.created", "incident.closed", "report.updated"} <= set(seen), seen
    print(f"  WebSocket: {sorted(set(seen))}")


if __name__ == "__main__":
    print("main (uçtan uca, kapalı test senaryosu)")
    main()
    print("test_websocket_events")
    test_websocket_events()
    print("TÜM TESTLER GEÇTİ")
