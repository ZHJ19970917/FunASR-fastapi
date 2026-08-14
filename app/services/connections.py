import logging

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket, client_id: str) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info("Client %s connected", client_id)

    def disconnect(self, websocket: WebSocket, client_id: str) -> None:
        self.active_connections.discard(websocket)
        logger.info("Client %s disconnected", client_id)

    async def send_json(self, websocket: WebSocket, message: dict) -> None:
        await websocket.send_json(message)


manager = ConnectionManager()
