"""Secure storage for original official result documents.

Documents are written with random opaque keys outside the web root and are only
reachable through an authenticated API route that checks ownership.
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.models import ResultDocument
from app.security import sha256_hex

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "text/html",
    "image/png",
    "image/jpeg",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DocumentValidationError(Exception):
    pass


@dataclass
class StoredDocument:
    storage_key: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str


def storage_root() -> Path:
    root = Path(settings.document_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_filename(name: str) -> str:
    cleaned = _SAFE_NAME.sub("_", (name or "document").strip())[:120] or "document"
    return cleaned.lstrip(".")


def _sniff_content_type(filename: str, declared: str, content: bytes) -> str:
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if content[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    declared = (declared or "").split(";")[0].strip().lower()
    if declared in ALLOWED_CONTENT_TYPES:
        return declared
    if filename.lower().endswith(".pdf"):
        return "application/pdf"
    if filename.lower().endswith((".html", ".htm")):
        return "text/html"
    return "application/octet-stream"


def store_document(
    *, result_id: str, filename: str, content: bytes, content_type: str, source_kind: str
) -> StoredDocument:
    if not content:
        raise DocumentValidationError("document is empty")
    if len(content) > settings.max_document_bytes:
        raise DocumentValidationError("document exceeds the configured size limit")

    resolved_type = _sniff_content_type(filename, content_type, content)
    if resolved_type == "application/octet-stream":
        raise DocumentValidationError("unsupported document type")

    digest = sha256_hex(content)
    key = f"{result_id}/{uuid.uuid4().hex}_{safe_filename(filename)}"
    path = storage_root() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)

    return StoredDocument(
        storage_key=key,
        filename=safe_filename(filename),
        content_type=resolved_type,
        size_bytes=len(content),
        sha256=digest,
    )


def read_document(storage_key: str) -> bytes:
    root = storage_root()
    path = (root / storage_key).resolve()
    if not str(path).startswith(str(root)) or not path.is_file():
        raise FileNotFoundError(storage_key)
    return path.read_bytes()


def delete_document(storage_key: str) -> None:
    root = storage_root()
    path = (root / storage_key).resolve()
    if str(path).startswith(str(root)) and path.is_file():
        path.unlink(missing_ok=True)


def document_response_headers(document: ResultDocument) -> dict[str, str]:
    return {
        "Content-Type": document.content_type,
        "Content-Length": str(document.size_bytes),
        "Content-Disposition": f'attachment; filename="{document.filename}"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
