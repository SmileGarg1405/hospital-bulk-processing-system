import pytest

from app.csv_parser import parse_and_validate

from tests.conftest import (
    VALID_CSV,
    VALID_CSV_NO_PHONE,
    EMPTY_CSV,
    MISSING_HEADER_CSV,
    TOO_MANY_ROWS_CSV,
    MISSING_NAME_CSV,
)


class TestParseAndValidate:
    def test_valid_csv(self):
        rows, result = parse_and_validate(VALID_CSV)
        assert result.valid is True
        assert result.total_rows == 2
        assert len(rows) == 2
        assert rows[0].name == "General Hospital"
        assert rows[0].address == "123 Main St"
        assert rows[0].phone == "555-1234"
        assert rows[0].row_number == 1

    def test_valid_csv_no_phone(self):
        rows, result = parse_and_validate(VALID_CSV_NO_PHONE)
        assert result.valid is True
        assert len(rows) == 2
        assert rows[0].phone is None

    def test_empty_csv_body(self):
        rows, result = parse_and_validate(EMPTY_CSV)
        assert result.valid is False
        assert len(rows) == 0
        assert any("no data" in e.message.lower() for e in result.errors)

    def test_missing_required_header(self):
        rows, result = parse_and_validate(MISSING_HEADER_CSV)
        assert result.valid is False
        assert any("address" in e.message.lower() for e in result.errors)

    def test_too_many_rows(self):
        rows, result = parse_and_validate(TOO_MANY_ROWS_CSV)
        assert result.valid is False
        assert any("25" in e.message for e in result.errors)

    def test_missing_name(self):
        rows, result = parse_and_validate(MISSING_NAME_CSV)
        assert result.valid is False
        assert any(e.field == "name" for e in result.errors)

    def test_completely_empty(self):
        rows, result = parse_and_validate("")
        assert result.valid is False

    def test_unknown_headers(self):
        csv = "name,address,phone,extra_col\nH1,A1,555,val\n"
        rows, result = parse_and_validate(csv)
        assert result.valid is False
        assert any("unknown" in e.message.lower() for e in result.errors)

    def test_whitespace_handling(self):
        csv = " name , address , phone \n  General Hospital , 123 Main St , 555-1234 \n"
        rows, result = parse_and_validate(csv)
        assert result.valid is True
        assert rows[0].name == "General Hospital"
        assert rows[0].address == "123 Main St"
        assert rows[0].phone == "555-1234"
