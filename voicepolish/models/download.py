"""Resumable HTTPS download with SHA-256 verification."""
import os
import urllib.error
import urllib.request
from pathlib import Path

from ..core import AppError, Cancelled, log
from .base import sha256_file


def download(url: str, dest: Path, sha256: str, progress=lambda f, m: None, cancel=None):
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(url, headers={"User-Agent": "VoicePolishStudio"})
    if have:
        request.add_header("Range", f"bytes={have}-")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if have and response.status != 206:
                have = 0
            total = have + int(response.headers.get("Content-Length") or 0)
            with open(part, "ab" if have else "wb") as out:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    block = response.read(1 << 18)
                    if not block:
                        break
                    out.write(block)
                    have += len(block)
                    if total:
                        progress(0.9 * have / total, f"Downloading {have >> 20}/{total >> 20} MB")
    except urllib.error.HTTPError as exc:
        if exc.code != 416:          # 416: the partial file is already complete
            raise AppError(f"Download failed (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, OSError) as exc:
        log.error("download failed: %s", exc)
        raise AppError("Download failed. Check your connection and try again; "
                       "it will resume where it stopped.") from exc
    progress(0.92, "Checking SHA-256")
    if sha256_file(part) != sha256:
        part.unlink()
        raise AppError("The downloaded file failed its SHA-256 check and was deleted.")
    os.replace(part, dest)
