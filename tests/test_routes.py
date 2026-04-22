import io

import pytest
import respx
from httpx import AsyncClient, Response, ASGITransport

from app.main import app
from app.batch_store import batch_store

from tests.conftest import BASE_URL, VALID_CSV, MISSING_HEADER_CSV, EMPTY_CSV


@pytest.fixture(autouse=True)
def clear_store():
    batch_store._batches.clear()
    yield
    batch_store._batches.clear()


@pytest.fixture
def transport():
    return ASGITransport(app=app)


@pytest.mark.asyncio
class TestBulkCreateEndpoint:
    async def test_successful_upload(self, transport):
        with respx.mock(base_url=BASE_URL) as mock:
            counter = {"val": 100}

            def create_resp(request):
                counter["val"] += 1
                return Response(201, json={"id": counter["val"], "name": "t", "active": False})

            mock.post("/hospitals/").mock(side_effect=create_resp)
            mock.patch(url__regex=r"/hospitals/batch/.+/activate").mock(
                return_value=Response(200, json={"activated": True})
            )

            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.post(
                    "/hospitals/bulk/",
                    files={"file": ("test.csv", io.BytesIO(VALID_CSV.encode()), "text/csv")},
                )

            assert resp.status_code == 200
            data = resp.json()
            assert data["total_hospitals"] == 2
            assert data["batch_activated"] is True
            assert len(data["hospitals"]) == 2

    async def test_invalid_csv_headers(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post(
                "/hospitals/bulk/",
                files={"file": ("test.csv", io.BytesIO(MISSING_HEADER_CSV.encode()), "text/csv")},
            )
        assert resp.status_code == 422

    async def test_empty_csv(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post(
                "/hospitals/bulk/",
                files={"file": ("test.csv", io.BytesIO(EMPTY_CSV.encode()), "text/csv")},
            )
        assert resp.status_code == 422


@pytest.mark.asyncio
class TestValidateEndpoint:
    async def test_validate_valid(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post(
                "/hospitals/bulk/validate",
                files={"file": ("test.csv", io.BytesIO(VALID_CSV.encode()), "text/csv")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["total_rows"] == 2

    async def test_validate_invalid(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post(
                "/hospitals/bulk/validate",
                files={"file": ("bad.csv", io.BytesIO(MISSING_HEADER_CSV.encode()), "text/csv")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False


@pytest.mark.asyncio
class TestStatusEndpoint:
    async def test_not_found(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.get("/hospitals/bulk/nonexistent/status")
        assert resp.status_code == 404

    async def test_status_after_upload(self, transport):
        with respx.mock(base_url=BASE_URL) as mock:
            mock.post("/hospitals/").mock(
                return_value=Response(201, json={"id": 1, "name": "t", "active": False})
            )
            mock.patch(url__regex=r"/hospitals/batch/.+/activate").mock(
                return_value=Response(200, json={"activated": True})
            )

            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                upload_resp = await ac.post(
                    "/hospitals/bulk/",
                    files={"file": ("test.csv", io.BytesIO(VALID_CSV.encode()), "text/csv")},
                )
                batch_id = upload_resp.json()["batch_id"]

                status_resp = await ac.get(f"/hospitals/bulk/{batch_id}/status")

            assert status_resp.status_code == 200
            assert status_resp.json()["batch_id"] == batch_id


@pytest.mark.asyncio
class TestResumeEndpoint:
    async def test_resume_not_found(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/hospitals/bulk/nonexistent/resume")
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestHealthEndpoints:
    async def test_root(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.get("/")
        assert resp.status_code == 200
        assert "Hospital Bulk Processing System" in resp.json()["service"]

    async def test_health(self, transport):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"
