"""Extract structured academic data from the official SIU result HTML.

Parsing is header-driven: columns are mapped by their header text rather than
fixed positions, so minor layout changes do not silently mis-assign marks.
Anything not present in the source is left as ``None`` — values are never
invented.
"""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from .models import ExtractedResult, ResultDocumentPayload, SubjectRow

SUBJECT_HEADER_HINTS = ("subject", "paper", "course")
CODE_HINTS = ("code",)
GRADE_HINTS = ("grade",)
CREDIT_HINTS = ("credit",)
MARKS_HINTS = ("mark", "score", "obtained")
STATUS_HINTS = ("status", "result", "pass", "remark")
MAX_MARKS_HINTS = ("max", "out of", "total mark")

_DOC_EXTENSIONS = (".pdf", ".doc", ".docx", ".png", ".jpg", ".jpeg")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\u00a0", " ")).strip()


def _to_float(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    return float(m.group(0)) if m else None


def _header_map(cells: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(cells):
        low = cell.lower()
        if any(h in low for h in CODE_HINTS) and "code" not in mapping:
            mapping["code"] = idx
        elif any(h in low for h in MAX_MARKS_HINTS) and "max_marks" not in mapping:
            mapping["max_marks"] = idx
        elif any(h in low for h in MARKS_HINTS) and "marks" not in mapping:
            mapping["marks"] = idx
        elif any(h in low for h in GRADE_HINTS) and "grade" not in mapping:
            mapping["grade"] = idx
        elif any(h in low for h in CREDIT_HINTS) and "credits" not in mapping:
            mapping["credits"] = idx
        elif any(h in low for h in STATUS_HINTS) and "status" not in mapping:
            mapping["status"] = idx
        elif any(h in low for h in SUBJECT_HEADER_HINTS) and "name" not in mapping:
            mapping["name"] = idx
    return mapping


def _rows(table: Tag) -> list[list[str]]:
    out: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [_clean(c.get_text(" ", strip=True)) for c in tr.find_all(["td", "th"])]
        if cells:
            out.append(cells)
    return out


def looks_like_result(html: str) -> bool:
    """Decide whether a portal response actually contains a result."""
    if not html:
        return False
    soup = BeautifulSoup(html, "lxml")
    text = _clean(soup.get_text(" ", strip=True)).lower()
    if len(text) < 40:
        return False
    has_score = any(k in text for k in ("sgpa", "cgpa", "grade", "result"))
    table_with_subjects = False
    for table in soup.find_all("table"):
        rows = _rows(table)
        for row in rows[:4]:
            joined = " ".join(row).lower()
            if any(h in joined for h in SUBJECT_HEADER_HINTS) and any(
                h in joined for h in GRADE_HINTS + MARKS_HINTS + CREDIT_HINTS
            ):
                table_with_subjects = True
                break
        if table_with_subjects:
            break
    return bool(table_with_subjects or (has_score and soup.find("table")))


def _extract_meta(soup: BeautifulSoup) -> dict[str, str | None]:
    text = _clean(soup.get_text(" ", strip=True))
    meta: dict[str, str | None] = {}

    def grab(label: str, pattern: str = r"([A-Za-z0-9 .\-/&()]+)") -> str | None:
        m = re.search(rf"{label}\s*[:\-]?\s*{pattern}", text, re.I)
        return _clean(m.group(1)) if m else None

    meta["student_name"] = grab(r"student\s*name") or grab(r"^name", r"([A-Za-z][A-Za-z .]+)")
    prn = re.search(r"PRN\s*[:\-]?\s*([A-Za-z0-9]+)", text, re.I)
    meta["prn"] = prn.group(1) if prn else None
    sem = re.search(r"semester\s*[:\-]?\s*([IVX]+|\d{1,2})", text, re.I)
    meta["semester"] = sem.group(1) if sem else None
    programme = re.search(r"programme\s*[:\-]?\s*([A-Za-z0-9 .\-/&()]+)", text, re.I)
    meta["programme"] = _clean(programme.group(1)) if programme else None
    institute = re.search(r"institute\s*[:\-]?\s*([A-Za-z0-9 .,\-/&()]+)", text, re.I)
    meta["institute"] = _clean(institute.group(1)) if institute else None
    result = re.search(r"(?:result|final result)\s*[:\-]?\s*(PASS|FAIL|PASSED|FAILED)", text, re.I)
    meta["status"] = result.group(1).upper() if result else None
    declared = re.search(r"(?:declared on|result date|date)\s*[:\-]?\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})", text, re.I)
    meta["declared_on"] = declared.group(1) if declared else None
    return meta


def _parse_subjects(soup: BeautifulSoup) -> list[SubjectRow]:
    subjects: list[SubjectRow] = []
    for table in soup.find_all("table"):
        rows = _rows(table)
        if len(rows) < 2:
            continue
        header_idx = None
        mapping: dict[str, int] = {}
        for i, row in enumerate(rows[:4]):
            candidate = _header_map(row)
            if "name" in candidate and ("grade" in candidate or "marks" in candidate or "credits" in candidate):
                header_idx, mapping = i, candidate
                break
        if header_idx is None:
            continue
        for row in rows[header_idx + 1 :]:
            def cell(key: str) -> str | None:
                idx = mapping.get(key)
                if idx is None or idx >= len(row):
                    return None
                return row[idx] or None

            name = cell("name")
            if not name or name.lower().startswith(("total", "sgpa", "cgpa")):
                continue
            grade = cell("grade")
            marks = cell("marks")
            credits = _to_float(cell("credits"))
            if not (grade or marks or credits):
                continue
            status = cell("status")
            is_backlog = bool(
                (status and re.search(r"back|fail|arrear|re-?appear", status, re.I))
                or (grade and grade.upper() in {"F", "FF", "I", "AB"})
            )
            subjects.append(
                SubjectRow(
                    code=cell("code"),
                    name=name,
                    marks=marks,
                    max_marks=cell("max_marks"),
                    grade=grade,
                    credits=credits,
                    status=status,
                    is_backlog=is_backlog,
                    raw_cells={str(i): v for i, v in enumerate(row)},
                )
            )
        if subjects:
            break
    return subjects


def _extract_documents(soup: BeautifulSoup, base_url: str, html: str) -> list[str]:
    """Return candidate official document URLs (not yet fetched)."""
    urls: list[str] = []
    for tag in soup.find_all(["a", "iframe", "embed", "object"]):
        for attr in ("href", "src", "data"):
            raw = tag.get(attr)
            if not raw or not isinstance(raw, str):
                continue
            low = raw.lower()
            if low.endswith(_DOC_EXTENSIONS) or "resultfile" in low or "tmflnm" in low:
                urls.append(urljoin(base_url, raw))
    # The live JS reads the generated filename from a hidden #tmflnm input.
    hidden = soup.find("input", attrs={"id": "tmflnm"})
    if isinstance(hidden, Tag) and hidden.get("value"):
        value = str(hidden["value"])
        urls.append(urljoin(base_url, value))
    seen: set[str] = set()
    unique = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            unique.append(u)
    return unique


def extract_result(html: str, *, base_url: str, season: str | None = None) -> ExtractedResult:
    soup = BeautifulSoup(html or "", "lxml")
    meta = _extract_meta(soup)
    subjects = _parse_subjects(soup)
    text = _clean(soup.get_text(" ", strip=True))

    sgpa_match = re.search(r"SGPA\s*[:\-]?\s*(\d+(?:\.\d+)?)", text, re.I)
    cgpa_match = re.search(r"CGPA\s*[:\-]?\s*(\d+(?:\.\d+)?)", text, re.I)
    credits_match = re.search(r"(?:total\s*credits?)\s*[:\-]?\s*(\d+(?:\.\d+)?)", text, re.I)

    semester: int | None = None
    if meta.get("semester"):
        raw = meta["semester"]
        roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
        semester = roman.get(raw.upper()) or (int(raw) if raw.isdigit() else None)

    sgpa = _to_float(sgpa_match.group(1)) if sgpa_match else None
    notes: dict = {"sgpa_source": "portal" if sgpa else "unavailable"}

    # Only derive SGPA when the portal supplies grade points AND credits for
    # every subject; derivation is labelled so the UI can distinguish it.
    if sgpa is None:
        gp = [s.grade_points for s in subjects]
        cr = [s.credits for s in subjects]
        if subjects and all(v is not None for v in gp) and all(v is not None for v in cr) and sum(cr or []) > 0:
            sgpa = round(sum(g * c for g, c in zip(gp, cr) if g is not None and c is not None) / sum(cr or [1]), 2)
            notes["sgpa_source"] = "derived"

    prn = meta.get("prn")
    prn_masked = None
    if prn:
        prn_masked = ("•" * max(0, len(prn) - 4)) + prn[-4:]

    return ExtractedResult(
        student_name=meta.get("student_name"),
        prn_masked=prn_masked,
        programme=meta.get("programme"),
        institute=meta.get("institute"),
        semester=semester,
        season=season,
        sgpa=sgpa,
        cgpa=_to_float(cgpa_match.group(1)) if cgpa_match else None,
        total_credits=_to_float(credits_match.group(1)) if credits_match else None,
        status=meta.get("status"),
        declared_on=meta.get("declared_on"),
        subjects=subjects,
        notes={**notes, "document_candidates": _extract_documents(soup, base_url, html)},
        raw_sha256=hashlib.sha256((html or "").encode("utf-8", "replace")).hexdigest(),
    )
