"""Public information about the installable Android app.

Nothing here is fabricated: the endpoint inspects the release directory and
reports what is actually present on disk. When no signed APK has been built the
response says so, and the web client offers PWA installation instead.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings

router = APIRouter(prefix="/api/app", tags=["app"])

_digest_cache: dict[tuple[str, int, float], str] = {}


def _apk_path() -> Path:
    return Path(settings.app_release_dir) / settings.app_release_apk_name


def _sha256(path: Path) -> str:
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime)
    cached = _digest_cache.get(key)
    if cached:
        return cached
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    value = digest.hexdigest()
    _digest_cache.clear()
    _digest_cache[key] = value
    return value


@router.get("/release")
def release_info() -> dict:
    """Describe the Android build that this deployment can actually serve."""
    path = _apk_path()
    if not path.is_file():
        return {
            "android": None,
            "pwa": {
                "available": True,
                "manifest": "/manifest.webmanifest",
                "display_mode": "standalone",
            },
            "note": "No signed APK has been published; the web app installs as a PWA.",
        }

    stat = path.stat()
    return {
        "android": {
            "file_name": path.name,
            "size_bytes": stat.st_size,
            "sha256": _sha256(path),
            "published_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
            "download_url": "/api/app/android.apk",
        },
        "pwa": {
            "available": True,
            "manifest": "/manifest.webmanifest",
            "display_mode": "standalone",
        },
        "note": None,
    }


@router.get("/android.apk")
def download_apk() -> FileResponse:
    path = _apk_path()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No signed APK has been published yet.")
    return FileResponse(
        path,
        media_type="application/vnd.android.package-archive",
        filename=path.name,
        headers={"X-Content-Type-Options": "nosniff"},
    )
