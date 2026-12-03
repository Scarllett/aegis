"""
Canlı bir AEGIS oturumunu panelin örnek veri modu için kaydeder (G4.5).

Backend çalışırken WebSocket olaylarını zamanlarıyla birlikte kaydeder. Simülatör bitip olaylar
kapanınca her olayın son tam kaydını ve model metriklerini de ekler. Çıktı, frontend'in örnek veri
modunun oynattığı dosyadır. İçerik gerçek sistemin çıktısıdır (gerçek olaylar, gerçek Llama raporları).

Kullanım:
  1) backend:    uvicorn aegis_api.main:app --port 8000          (backend/ klasöründen)
  2) kaydedici:  python backend/tools/record_session.py --seconds 660
  3) simülatör:  python simulator.py --rate 20 --limit 12000 --scenario ../data/edge_iiotset/scenario_holdout.csv
Çıktı: frontend/src/services/mock/session.json
"""

import argparse
import asyncio
import json
import time
from pathlib import Path

import requests
import websockets

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "src" / "services" / "mock" / "session.json"
STATS_EVERY_SECONDS = 5.0   # istatistik olaylarının tamamı gerekmez (dosya boyutu)


async def record(base: str, seconds: float) -> list:
    events, started, last_stats = [], None, -1e9
    async with websockets.connect(base.replace("http", "ws") + "/ws/events", max_size=2 ** 24) as ws:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.monotonic())))
            except asyncio.TimeoutError:
                break
            if msg["type"] in ("ping", "pong"):
                continue
            now = time.monotonic()
            if msg["type"] == "hello":
                started = now
            if msg["type"] == "stats.updated":
                if now - last_stats < STATS_EVERY_SECONDS:
                    continue
                last_stats = now
            events.append({"t": round(now - (started or now), 3), **msg})
            if len(events) % 200 == 0:
                print(f"  {len(events)} olay kaydedildi ({now - started:.0f} sn)")
    return events


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--seconds", type=float, default=660)
    args = ap.parse_args()
    events = asyncio.run(record(args.base, args.seconds))
    listing = requests.get(f"{args.base}/api/incidents", params={"limit": 500}, timeout=10).json()
    records = {i["id"]: requests.get(f"{args.base}/api/incidents/{i['id']}", timeout=10).json() for i in listing["items"]}
    session = {
        "_note": "Gerçek AEGIS oturumu kaydı (backend v3 + simülatör + yerel Llama 3). Örnek veri modunda yeniden oynatılır. "
                 "Kaydedici: backend/tools/record_session.py",
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "duration_seconds": events[-1]["t"] if events else 0,
        "events": events,
        "incidents": records,
        "stats": requests.get(f"{args.base}/api/stats", timeout=10).json(),
        "health": requests.get(f"{args.base}/api/health", timeout=10).json(),
        "model_metrics": requests.get(f"{args.base}/api/model/metrics", timeout=10).json(),
    }
    OUT.write_text(json.dumps(session, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    kinds = {}
    for e in events:
        kinds[e["type"]] = kinds.get(e["type"], 0) + 1
    print(f"Kaydedildi: {OUT} ({OUT.stat().st_size / 1e6:.2f} MB) | olaylar {kinds} | olay kaydı {len(records)}")


if __name__ == "__main__":
    main()
