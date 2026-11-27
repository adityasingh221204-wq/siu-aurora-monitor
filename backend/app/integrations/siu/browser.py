"""Optional headless-browser adapter.

The portal is currently server-rendered, so the HTTP adapter is preferred: it is
lighter and easier to observe. This module exists because the university may
introduce JavaScript-only verification (e.g. a CAPTCHA widget or a client-side
OTP step). It is used only when ``SIU_USE_BROWSER=true`` and Playwright is
installed. It never solves or bypasses a CAPTCHA; it detects one and stops.
"""

from __future__ import annotations

from app.config import settings
from app.logging_conf import get_logger

from .exceptions import CaptchaRequired, PortalUnavailable
from .models import PortalSnapshot
from .parser import parse_seat_block

logger = get_logger(__name__)

NOT_INSTALLED_MESSAGE = (
    "Browser automation is enabled but Playwright is not installed. "
    "Install it with `pip install playwright && playwright install chromium`."
)


def playwright_available() -> bool:
    try:
        import playwright  # noqa: F401

        return True
    except ImportError:
        return False


class BrowserAdapter:
    """Minimal, real browser flow mirroring the live page's JavaScript."""

    def __init__(self, headless: bool = True):
        self.headless = headless

    async def probe_prn(self, prn: str, season: str | None = None) -> PortalSnapshot:
        if not playwright_available():
            raise PortalUnavailable(NOT_INSTALLED_MESSAGE, detail="playwright_missing")

        from playwright.async_api import async_playwright

        url = f"{settings.siu_base_url.rstrip('/')}{settings.siu_result_page_path}"
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            try:
                page = await browser.new_page(user_agent=settings.siu_user_agent)
                await page.goto(url, wait_until="domcontentloaded", timeout=int(settings.siu_timeout_seconds * 1000))
                await page.fill("#login", prn)
                await page.click("#lgnbtn")
                await page.wait_for_timeout(4000)
                fragment = await page.inner_html("#seatnum")
                content = await page.content()
                if "captcha" in content.lower():
                    raise CaptchaRequired("portal presented a CAPTCHA")
                block = parse_seat_block(fragment)
                state = "RESULT_DETECTED" if block.has_seat_form else None
                return PortalSnapshot(
                    state=state or "UNKNOWN_PORTAL_STATE",
                    season=season,
                    evidence={
                        "stage": "browser_probe",
                        "has_seat_form": block.has_seat_form,
                        "requires_otp": block.requires_otp,
                        "fragment_length": len(fragment),
                    },
                    message=None if state else "browser probe did not find a recognised state",
                )
            finally:
                await browser.close()
