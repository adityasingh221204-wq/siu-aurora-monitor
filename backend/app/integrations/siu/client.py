"""HTTP client for the SIU portal.

Responsibilities: timeouts, bounded retries with exponential backoff, response
size limits, and mapping transport failures onto typed exceptions. It performs
no portal-specific logic, so it stays stable if the workflow changes.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import httpx

from app.config import settings
from app.logging_conf import get_logger

from .exceptions import NetworkFailure, PortalTimeout, PortalUnavailable, RateLimited

logger = get_logger(__name__)


@dataclass
class PortalResponse:
    url: str
    status_code: int
    text: str
    content_type: str
    elapsed_ms: int
    headers: dict[str, str] = field(default_factory=dict)
    truncated: bool = False

    @property
    def is_html(self) -> bool:
        return "html" in self.content_type or self.content_type.startswith("text/plain")

    @property
    def byte_length(self) -> int:
        return len(self.text.encode("utf-8", "replace"))

    @property
    def excerpt(self) -> str:
        import re

        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", self.text)).strip()[:300]


class PortalClient:
    """A per-check HTTP client with an isolated cookie jar."""

    def __init__(self, base_url: str | None = None, *, user_agent: str | None = None):
        self.base_url = (base_url or settings.siu_base_url).rstrip("/")
        self._user_agent = user_agent or settings.siu_user_agent
        timeout = httpx.Timeout(
            settings.siu_timeout_seconds, connect=settings.siu_connect_timeout_seconds
        )
        self._client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": self._user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-IN,en;q=0.9",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        )
        self.request_count = 0

    async def __aenter__(self) -> "PortalClient":
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    def url(self, path: str) -> str:
        if path.startswith("http"):
            return path
        return f"{self.base_url}{path if path.startswith('/') else '/' + path}"

    def _referer(self) -> str:
        return self.url(settings.siu_result_page_path)

    async def get(
        self,
        path: str,
        *,
        params: dict[str, str] | None = None,
        referer: str | None = None,
        max_retries: int | None = None,
    ) -> PortalResponse:
        url = self.url(path)
        retries = settings.siu_max_retries if max_retries is None else max_retries
        headers = {"Referer": referer or self._referer(), "X-Requested-With": "XMLHttpRequest"}
        last_error: Exception | None = None

        for attempt in range(retries + 1):
            started = time.perf_counter()
            try:
                self.request_count += 1
                response = await self._client.get(url, params=params, headers=headers)
                elapsed = int((time.perf_counter() - started) * 1000)
                text, truncated = await self._read_limited(response)
                result = PortalResponse(
                    url=str(response.url),
                    status_code=response.status_code,
                    text=text,
                    content_type=response.headers.get("content-type", ""),
                    elapsed_ms=elapsed,
                    headers=dict(response.headers),
                    truncated=truncated,
                )
                if response.status_code == 429:
                    retry_after = self._retry_after(response)
                    if attempt < retries:
                        await asyncio.sleep(min(retry_after, 30))
                        continue
                    raise RateLimited("portal rate limited", detail=f"retry_after={retry_after}")
                if response.status_code >= 500:
                    if attempt < retries:
                        await asyncio.sleep(self._backoff(attempt))
                        continue
                    raise PortalUnavailable("portal server error", detail=str(response.status_code))
                return result
            except httpx.TimeoutException as exc:
                last_error = exc
                if attempt < retries:
                    await asyncio.sleep(self._backoff(attempt))
                    continue
                raise PortalTimeout("portal request timed out", detail="timeout") from exc
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < retries:
                    await asyncio.sleep(self._backoff(attempt))
                    continue
                raise NetworkFailure("network error", detail=type(exc).__name__) from exc

        raise NetworkFailure("portal unreachable", detail=type(last_error).__name__ if last_error else None)

    async def get_bytes(self, path: str, *, referer: str | None = None) -> tuple[bytes, str]:
        """Fetch a binary document with a hard size ceiling."""
        url = self.url(path)
        try:
            response = await self._client.get(
                url, headers={"Referer": referer or self._referer()}
            )
        except httpx.TimeoutException as exc:
            raise PortalTimeout("document download timed out") from exc
        except httpx.HTTPError as exc:
            raise NetworkFailure("document download failed", detail=type(exc).__name__) from exc
        if response.status_code >= 400:
            raise PortalUnavailable("document download rejected", detail=str(response.status_code))
        content = response.content
        if len(content) > settings.max_document_bytes:
            raise PortalUnavailable("document exceeds size limit", detail=str(len(content)))
        return content, response.headers.get("content-type", "application/octet-stream")

    async def _read_limited(self, response: httpx.Response) -> tuple[str, bool]:
        limit = settings.siu_max_response_bytes
        content = response.content
        truncated = False
        if len(content) > limit:
            content = content[:limit]
            truncated = True
        encoding = response.encoding or "utf-8"
        return content.decode(encoding, errors="replace"), truncated

    @staticmethod
    def _backoff(attempt: int) -> float:
        return settings.siu_retry_backoff_seconds * (2**attempt)

    @staticmethod
    def _retry_after(response: httpx.Response) -> int:
        raw = response.headers.get("retry-after", "")
        try:
            return max(1, int(raw))
        except ValueError:
            return 15
