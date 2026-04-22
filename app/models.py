from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class BatchStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIALLY_FAILED = "partially_failed"


class RowStatus(str, Enum):
    PENDING = "pending"
    CREATED = "created"
    CREATED_AND_ACTIVATED = "created_and_activated"
    FAILED = "failed"


class HospitalRow(BaseModel):
    row_number: int
    name: str
    address: str
    phone: Optional[str] = None


class RowResult(BaseModel):
    row: int
    hospital_id: Optional[int] = None
    name: str
    status: RowStatus
    error: Optional[str] = None


class BulkProcessingResult(BaseModel):
    batch_id: str
    total_hospitals: int
    processed_hospitals: int
    failed_hospitals: int
    processing_time_seconds: float
    batch_activated: bool
    hospitals: list[RowResult]


class BatchState(BaseModel):
    batch_id: str
    status: BatchStatus = BatchStatus.PENDING
    total_hospitals: int = 0
    processed_hospitals: int = 0
    failed_hospitals: int = 0
    batch_activated: bool = False
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    hospitals: list[RowResult] = Field(default_factory=list)
    rows: list[HospitalRow] = Field(default_factory=list)


class ValidationError(BaseModel):
    row: Optional[int] = None
    field: Optional[str] = None
    message: str


class CSVValidationResult(BaseModel):
    valid: bool
    total_rows: int = 0
    errors: list[ValidationError] = Field(default_factory=list)


class ProgressMessage(BaseModel):
    batch_id: str
    row: int
    name: str
    status: RowStatus
    hospital_id: Optional[int] = None
    progress_pct: float
    processed: int
    total: int
