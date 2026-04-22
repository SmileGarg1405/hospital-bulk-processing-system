from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.batch_store import batch_store
from app.services.processor import ws_manager

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/{batch_id}")
async def websocket_progress(websocket: WebSocket, batch_id: str):
    """WebSocket endpoint for real-time batch processing progress updates."""
    await websocket.accept()
    await ws_manager.connect(batch_id, websocket)

    state = batch_store.get(batch_id)
    if state:
        await websocket.send_json({
            "type": "connected",
            "batch_id": batch_id,
            "status": state.status.value,
            "processed": state.processed_hospitals,
            "total": state.total_hospitals,
        })

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(batch_id, websocket)
