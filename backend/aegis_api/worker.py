"""
Rapor kuyruğu ve arka plan worker'ı (sürüm 3: OLAY başına bir rapor).

Olay açıldığında kimliği kuyruğa girer; RAG + Llama 3 işi burada sırayla yapılır. Tek worker
kullanılır, çünkü yerel Ollama aynı anda birden fazla isteği verimli işleyemez. Kuyruk dolarsa
olayın raporu 'skipped' olur; olayın kendisi yine kaydedilir ve gösterilir.

Rapor, olay AÇILDIĞI andaki kayda göre yazılır (aile, türler, varlık, önem). Olay büyümeye devam
eder; rapor yeniden üretilmez (Ollama yükünü sınırlamak için). Bu bir sınırlılıktır.
"""

import asyncio
import logging
import time
from typing import Awaitable, Callable, Optional

from .llm import ReportGenerator, build_prompt, parse_report
from .rag import KnowledgeBase
from .schemas import utc_now_iso
from .store import IncidentStore

logger = logging.getLogger("aegis.worker")

Publish = Callable[[dict], Awaitable[None]]


class ReportWorker:
    def __init__(self, store: IncidentStore, knowledge: KnowledgeBase, generator: ReportGenerator,
                 queue_size: int, publish: Optional[Publish] = None) -> None:
        self.store = store
        self.knowledge = knowledge
        self.generator = generator
        self.publish = publish
        self.queue: asyncio.Queue[str] = asyncio.Queue(maxsize=queue_size)
        self._task: Optional[asyncio.Task] = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="aegis-report-worker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def _publish(self, incident_id: str) -> None:
        record = self.store.get(incident_id)
        if record and self.publish:
            await self.publish(record)

    async def enqueue(self, incident_id: str) -> bool:
        try:
            self.queue.put_nowait(incident_id)
            return True
        except asyncio.QueueFull:
            self.store.update_report(incident_id, status="skipped",
                                     error="Rapor kuyruğu dolu; bu olay için rapor üretilmedi.")
            await self._publish(incident_id)
            return False

    async def _run(self) -> None:
        while True:
            incident_id = await self.queue.get()
            try:
                await self.process(incident_id)
            except asyncio.CancelledError:
                raise
            except Exception:  # worker asla ölmemeli
                logger.exception("Rapor işlenirken beklenmeyen hata (id=%s)", incident_id)
            finally:
                self.queue.task_done()

    async def process(self, incident_id: str) -> None:
        record = self.store.get(incident_id)
        if record is None:
            return
        started = time.perf_counter()
        self.store.update_report(incident_id, status="processing", started_at=utc_now_iso())
        await self._publish(incident_id)

        context, source, doc_ids, action_codes = await self.knowledge.retrieve(record["family"], record["types_ranked"])
        allowed = {c: self.knowledge.action_codes.get(c, c) for c in action_codes}
        self.store.update_report(incident_id, rag_source=source, rag_documents=doc_ids,
                                 allowed_actions=list(allowed))
        try:
            content = await self.generator.generate(build_prompt(record, context, allowed))
            parsed = parse_report(content, set(allowed))
            self.store.update_report(incident_id, status="ready", content=content,
                                     model=self.generator.model, **parsed)
            logger.info("Rapor hazır (%s, %s, aksiyonlar %s, biçim %s)", incident_id, record["family"],
                        parsed["actions"], "uygun" if parsed["format_ok"] else "BOZUK")
        except asyncio.TimeoutError:
            self.store.update_report(incident_id, status="failed", error="Llama 3 zaman aşımına uğradı.")
        except Exception as exc:
            logger.warning("Rapor üretilemedi (%s): %s", incident_id, exc)
            self.store.update_report(incident_id, status="failed",
                                     error=f"Llama 3 raporu üretilemedi: {type(exc).__name__}")
        finally:
            self.store.update_report(incident_id, completed_at=utc_now_iso(),
                                     duration_ms=int((time.perf_counter() - started) * 1000))
            await self._publish(incident_id)
