"""WebSocket bağlantı yöneticisi: bağlı tüm istemcilere olay yayını."""

import asyncio
import logging

from fastapi import WebSocket

logger = logging.getLogger("aegis.ws")

SEND_TIMEOUT_SECONDS = 5


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    @property
    def count(self) -> int:
        return len(self._clients)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._clients.add(websocket)
        logger.info("WebSocket bağlandı (toplam %d)", self.count)

    def disconnect(self, websocket: WebSocket) -> None:
        self._clients.discard(websocket)
        logger.info("WebSocket ayrıldı (toplam %d)", self.count)

    async def send(self, websocket: WebSocket, message: dict) -> bool:
        try:
            await asyncio.wait_for(websocket.send_json(message), SEND_TIMEOUT_SECONDS)
            return True
        except Exception:  # kopmuş veya yavaş istemci
            self.disconnect(websocket)
            return False

    async def broadcast(self, message: dict) -> None:
        if not self._clients:
            return
        clients = list(self._clients)
        await asyncio.gather(*(self.send(ws, message) for ws in clients))
