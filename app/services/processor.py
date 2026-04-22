from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone

from app.batch_store import BatchStore
from app.config import settings
from app.hospital_client import HospitalAPIError, HospitalClient
from app.models import (
    BatchState,
    BatchStatus,
    BulkProcessingResult,
    HospitalRow,
    ProgressMessage,
    RowResult,
    RowStatus,
)

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections for batch progress broadcasting."""

    def __init__(self) -> None:
        self._connections: dict[str, list] = {}

    async def connect(self, batch_id: str, websocket) -> None:
        if batch_id not in self._connections:
            self._connections[batch_id] = []
        self._connections[batch_id].append(websocket)

    def disconnect(self, batch_id: str, websocket) -> None:
        if batch_id in self._connections:
            self._connections[batch_id] = [
                ws for ws in self._connections[batch_id] if ws is not websocket
            ]
            if not self._connections[batch_id]:
                del self._connections[batch_id]

    async def broadcast(self, batch_id: str, message: ProgressMessage) -> None:
        if batch_id not in self._connections:
            return
        dead: list = []
        for ws in self._connections[batch_id]:
            try:
                await ws.send_json(message.model_dump())
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(batch_id, ws)


ws_manager = WebSocketManager()


async def _create_single_hospital(
    semaphore: asyncio.Semaphore,
    client: HospitalClient,
    store: BatchStore,
    batch_id: str,
    row: HospitalRow,
    total: int,
    processed_counter: dict,
) -> RowResult:
    async with semaphore:
        try:
            result = await client.create_hospital(
                name=row.name,
                address=row.address,
                phone=row.phone,
                batch_id=batch_id,
            )
            hospital_id = result.get("id")
            row_result = RowResult(
                row=row.row_number,
                hospital_id=hospital_id,
                name=row.name,
                status=RowStatus.CREATED,
            )
        except (HospitalAPIError, Exception) as exc:
            logger.error("Failed to create hospital row %d: %s", row.row_number, exc)
            row_result = RowResult(
                row=row.row_number,
                name=row.name,
                status=RowStatus.FAILED,
                error=str(exc),
            )

        store.record_result(batch_id, row_result)

        processed_counter["count"] += 1
        progress = ProgressMessage(
            batch_id=batch_id,
            row=row.row_number,
            name=row.name,
            status=row_result.status,
            hospital_id=row_result.hospital_id,
            progress_pct=round(processed_counter["count"] / total * 100, 1),
            processed=processed_counter["count"],
            total=total,
        )
        await ws_manager.broadcast(batch_id, progress)

        return row_result


async def process_bulk(
    rows: list[HospitalRow],
    batch_id: str,
    client: HospitalClient,
    store: BatchStore,
) -> BulkProcessingResult:
    start_time = time.time()

    state = BatchState(
        batch_id=batch_id,
        status=BatchStatus.PROCESSING,
        total_hospitals=len(rows),
        started_at=datetime.now(timezone.utc),
        rows=rows,
    )
    store.create(state)

    semaphore = asyncio.Semaphore(settings.max_concurrent_requests)
    counter: dict[str, int] = {"count": 0}

    tasks = [
        _create_single_hospital(semaphore, client, store, batch_id, row, len(rows), counter)
        for row in rows
    ]
    results = await asyncio.gather(*tasks)

    failed = [r for r in results if r.status == RowStatus.FAILED]
    batch_activated = False

    if not failed:
        try:
            await client.activate_batch(batch_id)
            batch_activated = True
            for r in results:
                r.status = RowStatus.CREATED_AND_ACTIVATED
                store.record_result(batch_id, r)
        except (HospitalAPIError, Exception) as exc:
            logger.error("Batch activation failed for %s: %s", batch_id, exc)

    if batch_activated:
        store.set_activated(batch_id)

    elapsed = round(time.time() - start_time, 2)

    final_status = BatchStatus.COMPLETED
    if len(failed) == len(rows):
        final_status = BatchStatus.FAILED
    elif failed:
        final_status = BatchStatus.PARTIALLY_FAILED

    store.finalize(batch_id, final_status)

    return BulkProcessingResult(
        batch_id=batch_id,
        total_hospitals=len(rows),
        processed_hospitals=len(rows) - len(failed),
        failed_hospitals=len(failed),
        processing_time_seconds=elapsed,
        batch_activated=batch_activated,
        hospitals=results,
    )


async def resume_batch(
    batch_id: str,
    client: HospitalClient,
    store: BatchStore,
) -> BulkProcessingResult | None:
    state = store.get(batch_id)
    if state is None:
        return None

    failed_rows = []
    for row in state.rows:
        matching = next((r for r in state.hospitals if r.row == row.row_number), None)
        if matching and matching.status == RowStatus.FAILED:
            failed_rows.append(row)

    if not failed_rows:
        elapsed = 0.0
        if state.started_at and state.completed_at:
            elapsed = (state.completed_at - state.started_at).total_seconds()
        return BulkProcessingResult(
            batch_id=batch_id,
            total_hospitals=state.total_hospitals,
            processed_hospitals=state.processed_hospitals,
            failed_hospitals=0,
            processing_time_seconds=round(elapsed, 2),
            batch_activated=state.batch_activated,
            hospitals=state.hospitals,
        )

    start_time = time.time()
    store.update_status(batch_id, BatchStatus.PROCESSING)

    semaphore = asyncio.Semaphore(settings.max_concurrent_requests)
    counter: dict[str, int] = {"count": 0}

    tasks = [
        _create_single_hospital(
            semaphore, client, store, batch_id, row, len(failed_rows), counter
        )
        for row in failed_rows
    ]
    new_results = await asyncio.gather(*tasks)

    updated_state = store.get(batch_id)
    assert updated_state is not None

    still_failed = [r for r in new_results if r.status == RowStatus.FAILED]
    all_ok = all(
        r.status != RowStatus.FAILED for r in updated_state.hospitals
    )

    batch_activated = updated_state.batch_activated
    if all_ok and not batch_activated:
        try:
            await client.activate_batch(batch_id)
            batch_activated = True
            for r in updated_state.hospitals:
                r.status = RowStatus.CREATED_AND_ACTIVATED
                store.record_result(batch_id, r)
            store.set_activated(batch_id)
        except (HospitalAPIError, Exception) as exc:
            logger.error("Batch activation failed on resume for %s: %s", batch_id, exc)

    elapsed = round(time.time() - start_time, 2)

    final_status = BatchStatus.COMPLETED if all_ok else BatchStatus.PARTIALLY_FAILED
    store.finalize(batch_id, final_status)
    final_state = store.get(batch_id)
    assert final_state is not None

    return BulkProcessingResult(
        batch_id=batch_id,
        total_hospitals=final_state.total_hospitals,
        processed_hospitals=final_state.total_hospitals - final_state.failed_hospitals,
        failed_hospitals=final_state.failed_hospitals,
        processing_time_seconds=elapsed,
        batch_activated=batch_activated,
        hospitals=final_state.hospitals,
    )
