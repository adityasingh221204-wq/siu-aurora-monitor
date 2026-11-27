"""Parsers for SIU portal HTML fragments.

The portal is Classic-ASP server-rendered HTML with injected fragments. These
parsers are deliberately tolerant: they look for structural evidence (form
fields, hidden inputs, table headers) before falling back to text matching.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag


@dataclass(frozen=True)
class SeasonOption:
    value: str
    label: str
    selected: bool


@dataclass
class SeatBlock:
    """The fragment returned by ``/rsstd/DspSeatnum``.

    ``mrkexmid`` identifies the exam event the portal wants a seat number for;
    it is required for every downstream call.
    """

    mrkexmid: str | None = None
    siudbnm: str | None = None
    seat_field_id: str | None = None
    requires_otp: bool = False
    feedback_pending: bool = False
    captcha_present: bool = False
    messages: list[str] = field(default_factory=list)
    has_seat_form: bool = False


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "lxml")


def parse_season_options(html: str) -> list[SeasonOption]:
    """Read the real season selector from the result page."""
    soup = _soup(html)
    select = soup.find("select", attrs={"id": "grp"}) or soup.find("select", attrs={"name": "grp"})
    if not isinstance(select, Tag):
        return []
    options: list[SeasonOption] = []
    for opt in select.find_all("option"):
        value = (opt.get("value") or "").strip()
        label = opt.get_text(strip=True)
        if not value and not label:
            continue
        options.append(
            SeasonOption(
                value=value or label,
                label=label or value,
                selected="selected" in (opt.attrs or {}),
            )
        )
    return options


def selected_season(options: list[SeasonOption]) -> SeasonOption | None:
    for opt in options:
        if opt.selected:
            return opt
    return options[0] if options else None


def parse_seat_block(html: str) -> SeatBlock:
    """Parse the DspSeatnum response into actionable portal evidence."""
    block = SeatBlock()
    soup = _soup(html)
    text = soup.get_text(" ", strip=True)
    lowered = text.lower()

    if soup.find("input", attrs={"type": "password"}):
        block.requires_otp = True
    if any(marker in lowered for marker in ("otp", "one time password", "one-time password")):
        block.requires_otp = True
    if "feedback" in lowered:
        block.feedback_pending = True
    if any(marker in lowered for marker in ("captcha", "recaptcha", "not a robot")):
        block.captcha_present = True

    # The live JS wires each row to element ids of the form txt<mrkexmid>.
    for inp in soup.find_all(["input", "button", "a"]):
        name = " ".join(inp.get("name") or "") + " " + " ".join(inp.get("id") or "")
        onclick = " ".join(inp.get("onclick") or "")
        match = re.search(r"txt(\d+)", name) or re.search(r"txt(\d+)", onclick)
        if match and not block.mrkexmid:
            block.mrkexmid = match.group(1)
            block.seat_field_id = f"txt{match.group(1)}"
        for attr in ("onclick", "name", "id"):
            raw = " ".join(inp.get(attr) or "")
            if raw:
                m2 = re.search(r"viewrslt(?:nw)?\((\d+)\s*,\s*['\"]?([^'\")]*)", raw)
                if m2:
                    block.mrkexmid = block.mrkexmid or m2.group(1)
                    block.siudbnm = block.siudbnm or m2.group(2)
                    if "viewrsltnw" in raw:
                        block.requires_otp = True

    if not block.mrkexmid:
        # Fallback: any hidden input whose value looks like an exam id.
        for hidden in soup.find_all("input", attrs={"type": "hidden"}):
            value = (hidden.get("value") or "").strip()
            name = (hidden.get("name") or hidden.get("id") or "").lower()
            if name in ("mrkexmid", "examid", "mrkexm") and value:
                block.mrkexmid = value
            elif name in ("siudbnm", "dbnm") and value:
                block.siudbnm = value

    if not block.seat_field_id:
        seat_input = soup.find("input", attrs={"id": re.compile(r"^txt", re.I)})
        if isinstance(seat_input, Tag):
            block.seat_field_id = seat_input.get("id")
            if not block.mrkexmid:
                m = re.search(r"(\d+)", str(block.seat_field_id))
                block.mrkexmid = m.group(1) if m else None

    block.has_seat_form = bool(
        block.mrkexmid
        or soup.find("input", attrs={"id": re.compile(r"^txt", re.I)})
        or soup.find("input", attrs={"name": re.compile(r"seat", re.I)})
    )
    if text:
        block.messages = [text[:300]]
    return block
