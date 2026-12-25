"""FFprobe inspection and FFmpeg audio extraction/conversion."""
import json
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .core import AppError, find_tool, run

EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wav", ".mp3", ".flac",
              ".aac", ".m4a", ".ogg"}


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass
class MediaInfo:
    path: str
    duration: float
    start_time: float
    format_name: str
    streams: list = field(default_factory=list)

    @property
    def audio(self):
        return [s for s in self.streams if s["codec_type"] == "audio"]

    @property
    def video(self):
        """The first real video stream (cover art is ignored)."""
        for s in self.streams:
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic"):
                return s
        return None

    def offset(self, stream) -> float:
        """Stream start relative to the start of the file, in seconds."""
        return _num(stream.get("start_time"), self.start_time) - self.start_time

    def describe_audio(self, s) -> str:
        lang = s.get("tags", {}).get("language", "")
        return (f"Track {self.audio.index(s) + 1}: {s.get('codec_name')} "
                f"{s.get('sample_rate')} Hz, {s.get('channels')} ch {lang}").strip()


def probe(path) -> MediaInfo:
    path = Path(path)
    if not path.is_file():
        raise AppError("The file does not exist.")
    if path.suffix.lower() not in EXTENSIONS:
        raise AppError(f"'{path.suffix}' files are not supported.")
    code, out, _ = run([find_tool("ffprobe"), "-v", "error", "-show_format",
                        "-show_streams", "-of", "json", path], check=False)
    data = json.loads(out or "{}")
    if code != 0 or not data.get("streams"):
        raise AppError("This file could not be read. It may be damaged or use an "
                       "unsupported codec.")
    fmt = data.get("format", {})
    info = MediaInfo(str(path), _num(fmt.get("duration")), _num(fmt.get("start_time")),
                     fmt.get("format_name", ""), data["streams"])
    if not info.audio:
        raise AppError("This file has no audio track to enhance.")
    return info


def audio_start(info: MediaInfo, stream) -> float:
    """When the first *decoded* sample plays, relative to the file start.

    Unlike stream start_time this accounts for encoder priming that is skipped.
    """
    _, out, _ = run([find_tool("ffprobe"), "-v", "error", "-select_streams",
                     str(stream["index"]), "-read_intervals", "%+#3", "-show_entries",
                     "frame=best_effort_timestamp_time", "-of", "csv=p=0", info.path],
                    what="Audio timestamp inspection")
    for line in out.splitlines():
        try:
            return float(line.strip(",")) - info.start_time
        except ValueError:
            continue
    return info.offset(stream)


def frame_rate(stream) -> float:
    try:
        return float(Fraction(stream.get("avg_frame_rate", "0/1")))
    except (ValueError, ZeroDivisionError):
        return 0.0


def ffmpeg(args, cancel=None, what="FFmpeg"):
    return run([find_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args],
               cancel=cancel, what=what)


def extract_audio(src, stream_index: int, out_wav, cancel=None):
    """Decode one audio stream at its own rate and channel count to float WAV.

    aresample=async=1 fills timestamp gaps with silence so the sample timeline
    matches the container timeline. The start offset is stored separately.
    """
    ffmpeg(["-i", src, "-map", f"0:{stream_index}", "-vn", "-af", "aresample=async=1",
            "-c:a", "pcm_f32le", "-rf64", "auto", out_wav], cancel, "Audio extraction")


def convert_rate(src, dst, rate: int, cancel=None):
    ffmpeg(["-i", src, "-ar", str(rate), "-c:a", "pcm_f32le", "-rf64", "auto", dst],
           cancel, "Sample-rate conversion")
