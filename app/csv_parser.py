from __future__ import annotations

import csv
import io
from typing import Tuple

from fastapi import UploadFile

from app.config import settings
from app.models import CSVValidationResult, HospitalRow, ValidationError

REQUIRED_HEADERS = {"name", "address"}
ALLOWED_HEADERS = {"name", "address", "phone"}


async def read_csv_content(file: UploadFile) -> str:
    content = await file.read()
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")


def _validate_headers(headers: list[str]) -> list[ValidationError]:
    errors: list[ValidationError] = []
    normalized = [h.strip().lower() for h in headers]

    missing = REQUIRED_HEADERS - set(normalized)
    if missing:
        errors.append(
            ValidationError(
                message=f"Missing required column(s): {', '.join(sorted(missing))}"
            )
        )

    unknown = set(normalized) - ALLOWED_HEADERS
    if unknown:
        errors.append(
            ValidationError(
                message=f"Unknown column(s): {', '.join(sorted(unknown))}. "
                f"Allowed columns: name, address, phone"
            )
        )

    return errors


def _validate_row(
    row_num: int, row: dict[str, str]
) -> Tuple[HospitalRow | None, list[ValidationError]]:
    errors: list[ValidationError] = []
    name = row.get("name", "").strip()
    address = row.get("address", "").strip()
    phone = row.get("phone", "").strip() or None

    if not name:
        errors.append(
            ValidationError(row=row_num, field="name", message="Name is required")
        )
    if not address:
        errors.append(
            ValidationError(
                row=row_num, field="address", message="Address is required"
            )
        )

    if errors:
        return None, errors

    return HospitalRow(row_number=row_num, name=name, address=address, phone=phone), []


def parse_and_validate(
    text: str,
) -> Tuple[list[HospitalRow], CSVValidationResult]:
    errors: list[ValidationError] = []
    rows: list[HospitalRow] = []

    try:
        reader = csv.DictReader(io.StringIO(text))
    except Exception as e:
        return [], CSVValidationResult(
            valid=False, errors=[ValidationError(message=f"Invalid CSV format: {e}")]
        )

    if reader.fieldnames is None:
        return [], CSVValidationResult(
            valid=False, errors=[ValidationError(message="CSV file is empty")]
        )

    normalized_fieldnames = [h.strip().lower() for h in reader.fieldnames]
    header_errors = _validate_headers(normalized_fieldnames)
    if header_errors:
        return [], CSVValidationResult(valid=False, errors=header_errors)

    # Re-parse with normalized headers
    reader = csv.DictReader(io.StringIO(text))
    all_rows = []
    for row in reader:
        normalized_row = {k.strip().lower(): v for k, v in row.items()}
        all_rows.append(normalized_row)

    if len(all_rows) == 0:
        return [], CSVValidationResult(
            valid=False,
            errors=[ValidationError(message="CSV file contains no data rows")],
        )

    if len(all_rows) > settings.max_csv_rows:
        return [], CSVValidationResult(
            valid=False,
            total_rows=len(all_rows),
            errors=[
                ValidationError(
                    message=f"CSV contains {len(all_rows)} rows, "
                    f"maximum allowed is {settings.max_csv_rows}"
                )
            ],
        )

    for idx, raw_row in enumerate(all_rows, start=1):
        hospital_row, row_errors = _validate_row(idx, raw_row)
        errors.extend(row_errors)
        if hospital_row:
            rows.append(hospital_row)

    validation = CSVValidationResult(
        valid=len(errors) == 0, total_rows=len(all_rows), errors=errors
    )
    return rows, validation


async def parse_upload(
    file: UploadFile,
) -> Tuple[list[HospitalRow], CSVValidationResult]:
    if file.content_type and file.content_type not in (
        "text/csv",
        "application/vnd.ms-excel",
        "application/octet-stream",
    ):
        return [], CSVValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    message=f"Invalid file type: {file.content_type}. Expected text/csv"
                )
            ],
        )

    text = await read_csv_content(file)
    return parse_and_validate(text)
