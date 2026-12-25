"""Errors, application folders, settings, logging and cancellable subprocesses."""
import json
import logging
import logging.handlers
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path


class AppError(Exception):
    """An error whose message is safe and useful to show to the user."""


class Cancelled(AppError):
    def __init__(self):
        super().__init__("The job was cancelled.")


def app_dir() -> Path:
    override = os.environ.get("VOICEPOLISH_HOME")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VoicePolishStudio"
    else:
        base = Path.home() / ".local" / "share" / "VoicePolishStudio"
    for sub in ("models", "projects", "cache", "exports", "logs", "settings", "tools"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def setup_logging():
    log = logging.getLogger("voicepolish")
    if not log.handlers:
        handler = logging.handlers.RotatingFileHandler(
            app_dir() / "logs" / "voicepolish.log", maxBytes=1_000_000,
            backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    return log


log = logging.getLogger("voicepolish")

DEFAULT_SETTINGS = {"active_model": "deepfilternet3", "python_path": "", "volume": 80,
                    "preset": "Natural Voice", "level_match": True}


def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    try:
        data.update(json.loads((app_dir() / "settings" / "settings.json").read_text("utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save_settings(data: dict):
    write_json(app_dir() / "settings" / "settings.json", data)


def write_json(path: Path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), "utf-8")
    os.replace(tmp, path)


def find_tool(name: str) -> str:
    """Locate ffmpeg/ffprobe: app tools folder, bundled folder, then PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    folders = [app_dir() / "tools"]
    if getattr(sys, "frozen", False):
        folders += [Path(sys.executable).parent / "ffmpeg",
                    Path(getattr(sys, "_MEIPASS", ".")) / "ffmpeg"]
    for folder in folders:
        if (folder / exe).is_file():
            return str(folder / exe)
    found = shutil.which(name)
    if not found:
        raise AppError(f"{name} was not found. Install FFmpeg (see README) or copy "
                       f"{exe} into {app_dir() / 'tools'}.")
    return found


def run(cmd, cancel: threading.Event | None = None, cwd=None, check=True, what="Command"):
    """Run a subprocess without a console window; kill it if cancel is set."""
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([str(c) for c in cmd], cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=flags)
    while True:
        try:
            out, err = proc.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.communicate()
                raise Cancelled()
    if check and proc.returncode != 0:
        log.error("%s failed (%s): %s\n%s", what, proc.returncode, cmd, err[-4000:])
        if "No space left" in err:
            raise AppError("There is not enough disk space to finish this step.")
        raise AppError(f"{what} failed. Details are in the log file.")
    return proc.returncode, out, err
