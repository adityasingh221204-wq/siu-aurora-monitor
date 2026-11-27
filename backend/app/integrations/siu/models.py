"""Typed value objects shared by the SIU integration layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SubjectRow:
    code: str | None = None
    name: str = ""
    marks: str | None = None
    max_marks: str | None = None
    grade: str | None = None
    grade_points: float | None = None
    credits: float | None = None
    status: str | None = None
    is_backlog: bool = False
    raw_cells: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResultDocumentPayload:
    filename: str
    content: bytes
    content_type: str
    source_kind: str = "portal_download"


@dataclass
class ExtractedResult:
    """Structured result extracted from the official portal HTML."""

    student_name: str | None = None
    prn_masked: str | None = None
    programme: str | None = None
    institute: str | None = None
    semester: int | None = None
    season: str | None = None
    sgpa: float | None = None
    cgpa: float | None = None
    total_credits: float | None = None
    status: str | None = None
    declared_on: str | None = None
    subjects: list[SubjectRow] = field(default_factory=list)
    documents: list[ResultDocumentPayload] = field(default_factory=list)
    notes: dict[str, Any] = field(default_factory=dict)
    raw_sha256: str | None = None

    @property
    def is_empty(self) -> bool:
        return not self.subjects and self.sgpa is None and self.cgpa is None


@dataclass
class PortalSnapshot:
    """Result of one portal probe, before any database persistence."""

    state: str
    season: str | None = None
    season_label: str | None = None
    http_status: int | None = None
    latency_ms: int | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    message: str | None = None
    error_code: str | None = None
    otp_context: dict[str, Any] | None = None
