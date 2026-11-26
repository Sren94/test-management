"""Temporary storage for the uploaded Excel. The file is deleted right after the analysis."""

import re
import tempfile
import time
import uuid
from pathlib import Path

TEMP_DIR = Path(tempfile.gettempdir()) / "test_management_imports"
MAX_AGE_SECONDS = 30 * 60
TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


def path_of(token: str) -> Path:
    if not TOKEN_RE.match(token or ""):
        raise ValueError("Invalid token.")
    return TEMP_DIR / f"{token}.xlsx"


def save_upload(uploaded) -> str:
    """Writes the uploaded file with a random name and returns its token."""
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    with open(path_of(token), "wb") as destination:
        for chunk in uploaded.chunks():
            destination.write(chunk)
    return token


def discard(token) -> None:
    try:
        path_of(token).unlink(missing_ok=True)
    except (ValueError, OSError):
        pass


def purge_old() -> None:
    """Deletes the temporary files that were abandoned (older than 30 minutes)."""
    if not TEMP_DIR.exists():
        return
    limit = time.time() - MAX_AGE_SECONDS
    for file in TEMP_DIR.glob("*.xlsx"):
        try:
            if file.stat().st_mtime < limit:
                file.unlink(missing_ok=True)
        except OSError:
            pass