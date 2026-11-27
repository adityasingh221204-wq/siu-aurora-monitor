"""Portal session management.

A "session" here is the cookie jar + season context for one legitimate visit to
the portal. The portal is stateless apart from classic ASP session cookies, so a
fresh session is cheap and always safe; we still reuse one within a single check
so multi-step flows (OTP verification) share cookies.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.config import settings
from app.logging_conf import get_logger

from . import selectors
from .client import PortalClient, PortalResponse
from .detector import detect_season
from .exceptions import SessionExpired
from .parser import SeasonOption, parse_season_options, selected_season

logger = get_logger(__name__)


@dataclass
class SessionContext:
    season: str | None = None
    season_label: str | None = None
    seasons: list[SeasonOption] = field(default_factory=list)
    db_name: str = settings.siu_db_name


class PortalSession:
    """Drives the official result workflow over a single cookie jar."""

    def __init__(self, client: PortalClient | None = None):
        self.client = client or PortalClient()
        self.context = SessionContext()

    async def __aenter__(self) -> "PortalSession":
        await self.open()
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self.client.close()

    async def open(self) -> SessionContext:
        """Load the result page and read the live season selector."""
        response = await self.client.get(settings.siu_result_page_path, max_retries=1)
        if response.status_code >= 500:
            from .exceptions import PortalUnavailable

            raise PortalUnavailable("result page unavailable", detail=str(response.status_code))
        detection = detect_season(response.text)
        options = parse_season_options(response.text)
        chosen = selected_season(options)
        self.context = SessionContext(
            season=detection.get("selected"),
            season_label=detection.get("label"),
            seasons=options,
            db_name=self._discover_db_name(response) or settings.siu_db_name,
        )
        return self.context

    @staticmethod
    def _discover_db_name(response: PortalResponse) -> str | None:
        import re

        m = re.search(r'id="dbnm"[^>]*value="([^"]+)"', response.text or "", re.I)
        return m.group(1).strip() if m else None

    async def probe_prn(self, prn: str) -> PortalResponse:
        """Stage 1: submit the PRN and read the seat-number block."""
        season = self.context.season or ""
        return await self.client.get(
            selectors.DSP_SEATNUM,
            params={
                selectors.FIELD_DB_NAME: self.context.db_name,
                selectors.FIELD_PRN: prn,
                selectors.FIELD_SEASON: season,
            },
        )

    async def request_otp(
        self, *, mrkexmid: str, siudbnm: str | None, seat_number: str, prn: str
    ) -> PortalResponse:
        """Trigger the portal's OTP dispatch (genuine user-initiated step)."""
        return await self.client.get(
            selectors.GEN_OTP,
            params={
                selectors.FIELD_DB_NAME: self.context.db_name,
                selectors.FIELD_EXAM_ID: mrkexmid,
                selectors.FIELD_SIU_DB: siudbnm or "",
                selectors.FIELD_SEAT: seat_number,
                "p": prn,
                selectors.FIELD_SEASON_PARAM: self.context.season or "",
            },
        )

    async def fetch_result(
        self,
        *,
        mrkexmid: str,
        siudbnm: str | None,
        seat_number: str,
        prn: str,
        otp: str | None = None,
    ) -> PortalResponse:
        """Request the result, with OTP when the portal requires it."""
        path = selectors.VIEW_RESULT_WITH_OTP if otp else selectors.VIEW_RESULT
        params = {
            selectors.FIELD_DB_NAME: self.context.db_name,
            selectors.FIELD_EXAM_ID: mrkexmid,
            selectors.FIELD_SIU_DB: siudbnm or "",
            selectors.FIELD_SEAT: seat_number,
            "p": prn,
            selectors.FIELD_SEASON_PARAM: self.context.season or "",
        }
        if otp:
            params[selectors.FIELD_OTP] = otp
        return await self.client.get(path, params=params)

    async def download_document(self, url: str) -> tuple[bytes, str]:
        return await self.client.get_bytes(url)

    async def fetch_declaration_table(self) -> PortalResponse:
        """Public, non-personal declaration table (season + result dates)."""
        return await self.client.get(
            selectors.DSP_RESULT_LIST,
            params={selectors.FIELD_DB_NAME: self.context.db_name},
            max_retries=1,
        )

    def ensure_fresh(self) -> None:
        if not self.context.season:
            raise SessionExpired("portal session has no season context")
