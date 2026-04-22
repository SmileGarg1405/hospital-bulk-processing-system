import pytest
import respx
from httpx import Response

from app.batch_store import BatchStore
from app.hospital_client import HospitalClient
from app.models import HospitalRow, RowStatus
from app.services.processor import process_bulk, resume_batch

from tests.conftest import BASE_URL


@pytest.fixture
def store():
    return BatchStore()


def _rows(n=2):
    return [
        HospitalRow(row_number=i + 1, name=f"Hospital {i+1}", address=f"Addr {i+1}")
        for i in range(n)
    ]


@pytest.mark.asyncio
class TestProcessBulk:
    async def test_all_succeed(self, store):
        with respx.mock(base_url=BASE_URL) as mock:
            hospital_id_counter = {"val": 100}

            def create_response(request):
                hospital_id_counter["val"] += 1
                return Response(201, json={
                    "id": hospital_id_counter["val"],
                    "name": "test",
                    "active": False,
                })

            mock.post("/hospitals/").mock(side_effect=create_response)
            mock.patch(url__regex=r"/hospitals/batch/.+/activate").mock(
                return_value=Response(200, json={"activated": True})
            )

            from httpx import AsyncClient
            client = HospitalClient(client=AsyncClient(base_url=BASE_URL))

            result = await process_bulk(_rows(2), "batch-123", client, store)

            assert result.total_hospitals == 2
            assert result.processed_hospitals == 2
            assert result.failed_hospitals == 0
            assert result.batch_activated is True
            assert all(
                h.status == RowStatus.CREATED_AND_ACTIVATED for h in result.hospitals
            )
            await client.client.aclose()

    async def test_partial_failure(self, store):
        with respx.mock(base_url=BASE_URL) as mock:
            call_count = {"val": 0}

            def create_response(request):
                call_count["val"] += 1
                if call_count["val"] == 1:
                    return Response(201, json={"id": 101, "name": "test", "active": False})
                return Response(500, text="Internal Server Error")

            mock.post("/hospitals/").mock(side_effect=create_response)

            from httpx import AsyncClient
            client = HospitalClient(client=AsyncClient(base_url=BASE_URL))

            result = await process_bulk(_rows(2), "batch-456", client, store)

            assert result.failed_hospitals == 1
            assert result.batch_activated is False
            await client.client.aclose()

    async def test_all_fail(self, store):
        with respx.mock(base_url=BASE_URL) as mock:
            mock.post("/hospitals/").mock(
                return_value=Response(500, text="Server Error")
            )

            from httpx import AsyncClient
            client = HospitalClient(client=AsyncClient(base_url=BASE_URL))

            result = await process_bulk(_rows(2), "batch-789", client, store)

            assert result.failed_hospitals == 2
            assert result.processed_hospitals == 0
            assert result.batch_activated is False
            await client.client.aclose()


@pytest.mark.asyncio
class TestResumeBatch:
    async def test_resume_not_found(self, store):
        from httpx import AsyncClient
        client = HospitalClient(client=AsyncClient(base_url=BASE_URL))
        result = await resume_batch("nonexistent", client, store)
        assert result is None
        await client.client.aclose()

    async def test_resume_with_failed_rows(self, store):
        with respx.mock(base_url=BASE_URL) as mock:
            call_count = {"val": 0}

            def create_response(request):
                call_count["val"] += 1
                if call_count["val"] <= 2:
                    if call_count["val"] == 2:
                        return Response(500, text="fail")
                    return Response(201, json={"id": 101, "name": "t", "active": False})
                return Response(201, json={"id": 102, "name": "t", "active": False})

            mock.post("/hospitals/").mock(side_effect=create_response)
            mock.patch(url__regex=r"/hospitals/batch/.+/activate").mock(
                return_value=Response(200, json={"activated": True})
            )

            from httpx import AsyncClient
            client = HospitalClient(client=AsyncClient(base_url=BASE_URL))

            await process_bulk(_rows(2), "resume-batch", client, store)

            result = await resume_batch("resume-batch", client, store)
            assert result is not None
            assert result.batch_activated is True
            await client.client.aclose()
