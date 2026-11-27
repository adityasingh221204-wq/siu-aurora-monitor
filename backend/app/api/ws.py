"""WebSocket endpoint for cross-device synchronisation.

Clients receive state-change events and re-fetch a full snapshot, so a dropped
connection or a backend restart can never leave a stale UI.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db import SessionLocal
from app.logging_conf import get_logger
from app.realtime import bus

from .deps import user_from_cookie

logger = get_logger(__name__)
router = APIRouter()

PING_INTERVAL_SECONDS = 25


@router.websocket("/api/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    db = SessionLocal()
    try:
        user = user_from_cookie(websocket, db)
    finally:
        db.close()

    if user is None:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    queue = await bus.subscribe(user.id)
    try:
        await websocket.send_text(json.dumps({"event": "connected", "data": {"user_id": user.id}}))
        while True:
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=PING_INTERVAL_SECONDS)
                await websocket.send_text(json.dumps(payload, default=str))
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"event": "ping", "data": {}}))
    except WebSocketDisconnect:
        pass
    except Exception:  # pragma: no cover - transport failure
        logger.debug("websocket closed unexpectedly")
    finally:
        await bus.unsubscribe(user.id, queue)
