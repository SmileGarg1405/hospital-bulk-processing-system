import io

import pytest
import respx
from httpx import AsyncClient

from app.batch_store import BatchStore
from app.hospital_client import HospitalClient
from app.main import app


VALID_CSV = "name,address,phone\nGeneral Hospital,123 Main St,555-1234\nCity Clinic,456 Oak Ave,555-5678\n"
VALID_CSV_NO_PHONE = "name,address\nGeneral Hospital,123 Main St\nCity Clinic,456 Oak Ave\n"
EMPTY_CSV = "name,address,phone\n"
MISSING_HEADER_CSV = "name,phone\nGeneral Hospital,555-1234\n"
TOO_MANY_ROWS_CSV = "name,address,phone\n" + "".join(
    f"Hospital {i},Address {i},555-{i:04d}\n" for i in range(25)
)
MISSING_NAME_CSV = "name,address,phone\n,123 Main St,555-1234\n"

BASE_URL = "https://hospital-directory.onrender.com"


@pytest.fixture
def sample_csv_file():
    return io.BytesIO(VALID_CSV.encode())


@pytest.fixture
def batch_store_fixture():
    return BatchStore()


@pytest.fixture
def mock_api():
    with respx.mock(base_url=BASE_URL) as mock:
        yield mock


@pytest.fixture
def hospital_client(mock_api):
    client = AsyncClient(base_url=BASE_URL)
    return HospitalClient(client=client)
