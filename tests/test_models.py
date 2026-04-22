from app.models import (
    BatchState,
    BatchStatus,
    BulkProcessingResult,
    HospitalRow,
    RowResult,
    RowStatus,
    CSVValidationResult,
    ValidationError,
    ProgressMessage,
)


class TestHospitalRow:
    def test_with_phone(self):
        row = HospitalRow(row_number=1, name="Test", address="123 St", phone="555")
        assert row.phone == "555"

    def test_without_phone(self):
        row = HospitalRow(row_number=1, name="Test", address="123 St")
        assert row.phone is None


class TestRowResult:
    def test_success(self):
        r = RowResult(row=1, hospital_id=42, name="H1", status=RowStatus.CREATED)
        assert r.error is None

    def test_failure(self):
        r = RowResult(row=1, name="H1", status=RowStatus.FAILED, error="timeout")
        assert r.hospital_id is None
        assert r.error == "timeout"


class TestBatchState:
    def test_defaults(self):
        s = BatchState(batch_id="abc")
        assert s.status == BatchStatus.PENDING
        assert s.hospitals == []
        assert s.total_hospitals == 0


class TestBulkProcessingResult:
    def test_serialization(self):
        r = BulkProcessingResult(
            batch_id="abc",
            total_hospitals=2,
            processed_hospitals=2,
            failed_hospitals=0,
            processing_time_seconds=1.5,
            batch_activated=True,
            hospitals=[
                RowResult(
                    row=1,
                    hospital_id=1,
                    name="H1",
                    status=RowStatus.CREATED_AND_ACTIVATED,
                ),
            ],
        )
        data = r.model_dump()
        assert data["batch_id"] == "abc"
        assert data["batch_activated"] is True


class TestCSVValidationResult:
    def test_valid(self):
        r = CSVValidationResult(valid=True, total_rows=5)
        assert r.errors == []

    def test_invalid(self):
        r = CSVValidationResult(
            valid=False,
            errors=[ValidationError(message="bad")],
        )
        assert len(r.errors) == 1


class TestProgressMessage:
    def test_fields(self):
        m = ProgressMessage(
            batch_id="x",
            row=1,
            name="H1",
            status=RowStatus.CREATED,
            hospital_id=10,
            progress_pct=50.0,
            processed=1,
            total=2,
        )
        d = m.model_dump()
        assert d["progress_pct"] == 50.0
