from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

MAX_RETRIES = 2
RETRY_BACKOFF_BASE = 1.0
RETRYABLE_STATUS_CODES = {502, 503, 504, 429}


class HospitalAPIError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class HospitalClient:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self._external_client = client
        self._owned_client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        if self._owned_client is None:
            self._owned_client = httpx.AsyncClient(
                base_url=settings.hospital_api_base_url,
                timeout=settings.request_timeout,
            )
        return self._owned_client

    async def close(self) -> None:
        if self._owned_client:
            await self._owned_client.aclose()
            self._owned_client = None

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = await self.client.request(method, url, **kwargs)
                if response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
                    wait = RETRY_BACKOFF_BASE * (2 ** attempt)
                    logger.warning(
                        "Retryable status %d for %s %s, attempt %d, waiting %.1fs",
                        response.status_code, method, url, attempt + 1, wait,
                    )
                    await asyncio.sleep(wait)
                    continue
                return response
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
                last_exc = exc
                if attempt < MAX_RETRIES:
                    wait = RETRY_BACKOFF_BASE * (2 ** attempt)
                    logger.warning(
                        "Connection error for %s %s, attempt %d: %s, waiting %.1fs",
                        method, url, attempt + 1, exc, wait,
                    )
                    await asyncio.sleep(wait)
                    continue
                raise HospitalAPIError(
                    f"Failed after {MAX_RETRIES + 1} attempts: {exc}"
                ) from last_exc

        raise HospitalAPIError(f"Failed after {MAX_RETRIES + 1} attempts: {last_exc}")

    async def create_hospital(
        self,
        name: str,
        address: str,
        phone: str | None,
        batch_id: str,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": name,
            "address": address,
            "creation_batch_id": batch_id,
        }
        if phone:
            payload["phone"] = phone

        response = await self._request_with_retry(
            "POST", "/hospitals/", json=payload
        )
        if response.status_code not in (200, 201):
            raise HospitalAPIError(
                f"Create hospital failed: {response.status_code} - {response.text}",
                status_code=response.status_code,
            )
        return response.json()

    async def activate_batch(self, batch_id: str) -> dict[str, Any]:
        response = await self._request_with_retry(
            "PATCH", f"/hospitals/batch/{batch_id}/activate"
        )
        if response.status_code not in (200, 204):
            raise HospitalAPIError(
                f"Batch activation failed: {response.status_code} - {response.text}",
                status_code=response.status_code,
            )
        return response.json() if response.text else {}

    async def get_batch(self, batch_id: str) -> list[dict[str, Any]]:
        response = await self._request_with_retry(
            "GET", f"/hospitals/batch/{batch_id}"
        )
        if response.status_code != 200:
            raise HospitalAPIError(
                f"Get batch failed: {response.status_code} - {response.text}",
                status_code=response.status_code,
            )
        return response.json()

    async def delete_batch(self, batch_id: str) -> None:
        response = await self._request_with_retry(
            "DELETE", f"/hospitals/batch/{batch_id}"
        )
        if response.status_code not in (200, 204):
            raise HospitalAPIError(
                f"Delete batch failed: {response.status_code} - {response.text}",
                status_code=response.status_code,
            )
