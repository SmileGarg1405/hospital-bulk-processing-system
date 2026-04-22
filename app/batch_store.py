from __future__ import annotations

import threading
from typing import Optional

from app.models import BatchState, BatchStatus, RowResult


class BatchStore:
    """Thread-safe in-memory store for batch processing state."""

    def __init__(self) -> None:
        self._batches: dict[str, BatchState] = {}
        self._lock = threading.Lock()

    def create(self, batch: BatchState) -> None:
        with self._lock:
            self._batches[batch.batch_id] = batch

    def get(self, batch_id: str) -> Optional[BatchState]:
        with self._lock:
            state = self._batches.get(batch_id)
            return state.model_copy(deep=True) if state else None

    def update_status(self, batch_id: str, status: BatchStatus) -> None:
        with self._lock:
            if batch_id in self._batches:
                self._batches[batch_id].status = status

    def record_result(self, batch_id: str, result: RowResult) -> None:
        with self._lock:
            state = self._batches.get(batch_id)
            if state is None:
                return
            existing = next(
                (i for i, r in enumerate(state.hospitals) if r.row == result.row),
                None,
            )
            if existing is not None:
                state.hospitals[existing] = result
            else:
                state.hospitals.append(result)

            state.processed_hospitals = sum(
                1 for r in state.hospitals if r.status != "pending"
            )
            state.failed_hospitals = sum(
                1 for r in state.hospitals if r.status == "failed"
            )

    def set_activated(self, batch_id: str) -> None:
        with self._lock:
            if batch_id in self._batches:
                self._batches[batch_id].batch_activated = True

    def finalize(self, batch_id: str, status: BatchStatus) -> Optional[BatchState]:
        with self._lock:
            state = self._batches.get(batch_id)
            if state is None:
                return None
            from datetime import datetime, timezone

            state.status = status
            state.completed_at = datetime.now(timezone.utc)
            return state.model_copy(deep=True)

    def list_batches(self) -> list[BatchState]:
        with self._lock:
            return [s.model_copy(deep=True) for s in self._batches.values()]


batch_store = BatchStore()
