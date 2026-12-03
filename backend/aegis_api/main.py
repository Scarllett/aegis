"""
AEGIS Backend API v3 (G3)

Çalıştırma (backend/ klasöründen):
    uvicorn aegis_api.main:app --port 8000
Canlı akış (ml/edge/ klasöründen, kuru çalıştırmayla aynı zaman ölçeği için 20 paket/sn):
    python simulator.py --rate 20

Akış:  paket -> olay motoru (ml/edge/incidents.py, kural incident_rule.json)
             -> olay kaydı (varlık + önem) -> olay açılınca Llama 3 raporu (RAG ile)

Endpointler
    POST /api/alert              Simülatörden Edge-IIoTset paket sonucu alır
    GET  /api/incidents          Olay listesi (filtre: status, family, severity, asset)
    GET  /api/incidents/{id}     Olay detayı: örnek paketler, önem gerekçesi, Llama 3 raporu
    GET  /api/health             Backend, ChromaDB, Ollama, worker, olay motoru durumu
    GET  /api/stats              Trafik sayaçları + olay sayaçları
    GET  /api/model/metrics      Model metrikleri (ml/models/edge/metrics.json)
    WS   /ws/events              Canlı olaylar

WebSocket olayları ({"type", "data", "ts"} zarfıyla)
    hello              Bağlanınca: anlık istatistik
    incident.created   Yeni olay (özet)
    incident.updated   Olay büyüdü (özet; olay başına en fazla saniyede bir)
    incident.closed    Olay kapandı (özet)
    report.updated     Rapor durumu değişti (tam kayıt)
    stats.updated      Sayaçlar değişti (en fazla saniyede bir)
    ping               Sunucu heartbeat'i; istemci "ping" gönderirse "pong" döner
"""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from typing import Callable, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import (
    CORS_ORIGINS, ML_DIR, MODEL_METRICS_PATH, REPORT_QUEUE_SIZE, STATS_BROADCAST_SECONDS, WS_HEARTBEAT_SECONDS,
)
from .events import ConnectionManager
from .incident_view import incident_record, incident_summary
from .llm import ReportGenerator
from .rag import KnowledgeBase
from .schemas import EdgePacket, event, utc_now_iso
from .store import IncidentStore, TrafficStats
from .worker import ReportWorker

from incidents import IncidentEngine, IncidentRule  # noqa: E402  (config ml/edge'i yola ekler)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("aegis.api")

RULE_PATH = ML_DIR / "models" / "edge" / "incident_rule.json"
UPDATE_BROADCAST_SECONDS = 1.0
IDLE_CHECK_SECONDS = 1.0

Family = Literal["ddos", "recon", "mitm", "injection", "malware"]
Severity = Literal["low", "medium", "high", "critical"]
Status = Literal["open", "closed"]


def load_rule() -> tuple[IncidentRule, str]:
    if RULE_PATH.exists():
        return IncidentRule(**json.loads(RULE_PATH.read_text(encoding="utf-8"))["rule"]), RULE_PATH.name
    logger.warning("incident_rule.json yok; varsayılan olay kuralı kullanılıyor (python ml/edge/incident_eval.py).")
    return IncidentRule(), "varsayılan"


class AppState:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.clock = clock  # testlerde senaryo zamanıyla değiştirilir
        self.traffic = TrafficStats()
        self.incidents = IncidentStore()
        self.rule, self.rule_source = load_rule()
        self.engine = IncidentEngine(self.rule)
        self.manager = ConnectionManager()
        self.knowledge = KnowledgeBase()
        self.generator = ReportGenerator()
        self.worker = ReportWorker(self.incidents, self.knowledge, self.generator, REPORT_QUEUE_SIZE,
                                   publish=self._publish_report)
        self.stats_dirty = False
        self.started_monotonic = time.monotonic()
        self._last_update_sent: dict[str, float] = {}
        self._tasks: list[asyncio.Task] = []

    def stats(self) -> dict:
        return {"traffic": self.traffic.snapshot(), "incidents": self.incidents.stats(),
                "report_queue": self.worker.queue.qsize()}

    async def _publish_report(self, record: dict) -> None:
        await self.manager.broadcast(event("report.updated", record))

    async def handle_events(self, events: list) -> None:
        now = time.monotonic()
        for kind, inc in events:
            record = self.incidents.upsert(incident_record(inc))
            self.stats_dirty = True
            if kind == "opened":
                logger.info("[!] YENİ OLAY %s | %s | %s -> %s | önem %s", record["id"], record["family"],
                            record["peer"], record["target"], record["severity"])
                await self.manager.broadcast(event("incident.created", incident_summary(record)))
                await self.worker.enqueue(record["id"])
            elif kind == "closed":
                self._last_update_sent.pop(record["id"], None)
                await self.manager.broadcast(event("incident.closed", incident_summary(record)))
            elif now - self._last_update_sent.get(record["id"], 0) >= UPDATE_BROADCAST_SECONDS:
                self._last_update_sent[record["id"]] = now
                await self.manager.broadcast(event("incident.updated", incident_summary(record)))

    async def _stats_loop(self) -> None:
        while True:
            await asyncio.sleep(STATS_BROADCAST_SECONDS)
            if self.stats_dirty and self.manager.count:
                self.stats_dirty = False
                await self.manager.broadcast(event("stats.updated", self.stats()))

    async def _idle_loop(self) -> None:
        """Trafik dursa bile sessiz olayların kapanması için."""
        while True:
            await asyncio.sleep(IDLE_CHECK_SECONDS)
            await self.handle_events(self.engine.close_idle(self.clock()))

    async def start(self) -> None:
        await asyncio.to_thread(self.knowledge.connect)
        self.worker.start()
        self._tasks = [asyncio.create_task(self._stats_loop(), name="aegis-stats"),
                       asyncio.create_task(self._idle_loop(), name="aegis-idle")]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await self.worker.stop()


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = AppState(clock=getattr(app.state, "clock", time.time))
    app.state.aegis = state
    await state.start()
    logger.info("AEGIS API v%s hazır. Olay kuralı (%s): %s. CORS: %s",
                __version__, state.rule_source, state.rule.to_dict(), CORS_ORIGINS)
    yield
    await state.stop()


app = FastAPI(title="AEGIS Backend API", version=__version__, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def get_state(request: Request) -> AppState:
    return request.app.state.aegis


# ---------------------------------------------------------------- ingest

@app.post("/api/alert")
async def receive_packet(packet: EdgePacket, request: Request):
    state = get_state(request)
    state.traffic.record(packet)
    state.stats_dirty = True
    events = state.engine.process({
        "prediction": packet.prediction, "family": packet.family, "confidence": packet.confidence,
        "context": packet.context.model_dump(), "flow_id": packet.flow_id, "evidence": packet.evidence,
    }, state.clock())
    await state.handle_events(events)
    if not packet.is_attack:
        return {"status": "counted", "prediction": "Normal"}
    opened = [inc.id for kind, inc in events if kind == "opened"]
    return JSONResponse(status_code=202, content={
        "status": "accepted", "prediction": packet.prediction, "family": packet.family,
        "incident_opened": opened[0] if opened else None,
    })


# ---------------------------------------------------------------- read

@app.get("/api/incidents")
async def list_incidents(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    status: Optional[Status] = None,
    family: Optional[Family] = None,
    severity: Optional[Severity] = None,
    asset: Optional[str] = Query(None, max_length=32, pattern=r"^[a-z_]+$"),
):
    total, items = get_state(request).incidents.list(status=status, family=family, severity=severity,
                                                     asset=asset, limit=limit, offset=offset)
    return {"total": total, "items": [incident_summary(r) for r in items]}


@app.get("/api/incidents/{incident_id}")
async def get_incident(incident_id: str, request: Request):
    record = get_state(request).incidents.get(incident_id)
    if record is None:
        raise HTTPException(404, "Olay bulunamadı.")
    return record


@app.get("/api/health")
async def health(request: Request):
    state = get_state(request)
    components = {
        "api": {"status": "ok", "version": __version__},
        "knowledge_base": state.knowledge.status,
        "llm": await state.generator.health(),
        "report_worker": {"status": "ok" if state.worker.running else "down",
                          "queue_size": state.worker.queue.qsize(), "queue_capacity": state.worker.queue.maxsize},
        "incident_engine": {"status": "ok", "rule": state.rule.to_dict(), "rule_source": state.rule_source,
                            "protected_ips": sorted(state.engine.protected), "open": len(state.engine.open)},
        "websocket": {"status": "ok", "clients": state.manager.count},
    }
    overall = "ok" if all(c["status"] == "ok" for c in components.values()) else "degraded"
    return {"status": overall, "server_time": utc_now_iso(),
            "uptime_seconds": int(time.monotonic() - state.started_monotonic), "components": components}


@app.get("/api/stats")
async def stats(request: Request):
    return get_state(request).stats()


@app.get("/api/model/metrics")
async def model_metrics():
    if not MODEL_METRICS_PATH.exists():
        raise HTTPException(404, "metrics.json bulunamadı. 'python ml/edge/train.py' ile modeli eğitin.")
    return json.loads(MODEL_METRICS_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- live

@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    state: AppState = websocket.app.state.aegis
    await state.manager.connect(websocket)
    try:
        await state.manager.send(websocket, event("hello", {"version": __version__, "stats": state.stats()}))
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive_text(), WS_HEARTBEAT_SECONDS)
            except asyncio.TimeoutError:
                if not await state.manager.send(websocket, event("ping", None)):
                    break
                continue
            if message.strip().lower() == "ping":
                await state.manager.send(websocket, event("pong", None))
    except WebSocketDisconnect:
        pass
    finally:
        state.manager.disconnect(websocket)
