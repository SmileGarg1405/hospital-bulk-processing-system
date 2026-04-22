from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, UploadFile, File

from app.batch_store import batch_store
from app.csv_parser import parse_upload, parse_and_validate, read_csv_content
from app.hospital_client import HospitalClient
from app.models import BulkProcessingResult, CSVValidationResult
from app.services.processor import process_bulk, resume_batch

router = APIRouter(prefix="/hospitals/bulk", tags=["Bulk Processing"])


@router.post("/", response_model=BulkProcessingResult)
async def bulk_create_hospitals(file: UploadFile = File(...)):
    """
    Upload a CSV file to bulk-create hospitals.

    CSV format: name,address,phone (phone is optional).
    Maximum 20 hospitals per upload.
    """
    rows, validation = await parse_upload(file)

    if not validation.valid:
        raise HTTPException(status_code=422, detail={
            "message": "CSV validation failed",
            "errors": [e.model_dump() for e in validation.errors],
        })

    batch_id = str(uuid.uuid4())
    client = HospitalClient()

    try:
        result = await process_bulk(rows, batch_id, client, batch_store)
    finally:
        await client.close()

    return result


@router.get("/{batch_id}/status")
async def get_batch_status(batch_id: str):
    """Get the current processing status for a batch."""
    state = batch_store.get(batch_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} not found")

    return {
        "batch_id": state.batch_id,
        "status": state.status,
        "total_hospitals": state.total_hospitals,
        "processed_hospitals": state.processed_hospitals,
        "failed_hospitals": state.failed_hospitals,
        "batch_activated": state.batch_activated,
        "started_at": state.started_at.isoformat() if state.started_at else None,
        "completed_at": state.completed_at.isoformat() if state.completed_at else None,
        "hospitals": [h.model_dump() for h in state.hospitals],
    }


@router.post("/{batch_id}/resume", response_model=BulkProcessingResult)
async def resume_failed_batch(batch_id: str):
    """Resume processing for a batch that had failures."""
    state = batch_store.get(batch_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} not found")

    client = HospitalClient()
    try:
        result = await resume_batch(batch_id, client, batch_store)
    finally:
        await client.close()

    if result is None:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} not found")

    return result


@router.post("/validate", response_model=CSVValidationResult)
async def validate_csv(file: UploadFile = File(...)):
    """
    Validate a CSV file without processing it.
    Returns validation results including any errors found.
    """
    text = await read_csv_content(file)
    _, validation = parse_and_validate(text)
    return validation
