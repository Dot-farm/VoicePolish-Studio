"""Replace one audio stream while stream-copying video, and verify synchronisation."""
import json
import os
import tempfile
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf

from . import media
from .core import AppError, app_dir, find_tool, run
from .project import add_history, check_destination

CODECS = {".mp4": ["aac", "256k"], ".mov": ["aac", "256k"], ".mkv": ["flac", None],
          ".webm": ["libopus", "160k"], ".avi": ["pcm_s16le", None]}


def export_video(project, dest, cancel=None, overwrite=False) -> Path:
    info = project.info
    if info.video is None:
        raise AppError("This project has no video.")
    if not project.enhanced.is_file():
        raise AppError("Enhance the audio before replacing it.")
    dest = check_destination(dest, project.source, overwrite)
    ext = dest.suffix.lower()
    if ext != project.source.suffix.lower():
        raise AppError(f"Keep the source container ({project.source.suffix}) so the video "
                       "stream can be copied unchanged.")
    if ext not in CODECS:
        raise AppError(f"Video export to {ext} is not supported.")
    offset = project.data["start_offset"]
    maps, audio_number, replaced = [], 0, None
    for stream in info.streams:
        if stream["codec_type"] not in ("video", "audio", "subtitle"):
            continue  # data/timecode streams cannot be copied reliably
        if stream["index"] == project.data["stream_index"]:
            maps += ["-map", "1:a:0"]
            replaced = audio_number
        else:
            maps += ["-map", f"0:{stream['index']}"]
        audio_number += stream["codec_type"] == "audio"
    codec, bitrate = CODECS[ext]
    enc = [f"-c:a:{replaced}", codec] + ([f"-b:a:{replaced}", bitrate] if bitrate else [])
    if codec == "libopus":
        enc += [f"-ar:a:{replaced}", "48000"]
    elif codec == "aac" and project.data["sample_rate"] > 96000:
        enc += [f"-ar:a:{replaced}", "48000"]
    old = project.stream
    if old.get("tags", {}).get("language"):
        enc += [f"-metadata:s:a:{replaced}", f"language={old['tags']['language']}"]
    flags = [k for k in ("default", "forced") if old.get("disposition", {}).get(k)]
    enc += [f"-disposition:a:{replaced}", "+".join(flags) or "0"]
    if ext in (".mp4", ".mov"):
        enc += ["-movflags", "+faststart"]
    shift = ["-itsoffset", f"{offset:.6f}"]
    if codec == "aac" and offset > 0.0005:
        # MP4/MOV lose the AAC priming skip if the track starts late, which would
        # delay speech by ~21 ms. Write the offset as explicit leading silence.
        samples = round(offset * project.data["sample_rate"])
        enc += [f"-filter:a:{replaced}", f"adelay={samples}S:all=1"]
        shift = []
    tmp = dest.with_name(f".{uuid.uuid4().hex[:8]}{ext}")
    try:
        media.ffmpeg(["-i", project.source, *shift, "-i", project.enhanced,
                      *maps, "-map_metadata", "0", "-map_chapters", "0", "-c", "copy", *enc, tmp],
                     cancel, "Video export")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    add_history("Exported video", project.data["name"], str(dest), project.folder)
    return dest


def _video_packets(path, info):
    _, out, _ = run([find_tool("ffprobe"), "-v", "error", "-select_streams",
                     str(info.video["index"]), "-show_entries", "packet=pts_time,duration_time",
                     "-of", "json", path], what="Timestamp inspection")
    packets = json.loads(out)["packets"]
    pts = np.sort([float(p["pts_time"]) for p in packets if "pts_time" in p]) - info.start_time
    last = float(packets[-1].get("duration_time", 0)) if packets else 0.0
    return pts, (float(pts[-1] - pts[0]) + last if len(pts) else 0.0)


def _video_hash(path, index, cancel):
    _, out, _ = media.ffmpeg(["-i", path, "-map", f"0:{index}", "-c", "copy", "-f", "md5", "-"],
                             cancel, "Video stream hashing")
    return out.strip()


def _lag(reference, other, max_lag):
    """Samples by which `other` is late relative to `reference` (None if silent)."""
    if np.abs(reference).max(initial=0) < 1e-4:
        return None
    n = 1 << int(np.ceil(np.log2(len(reference) * 2)))
    corr = np.fft.irfft(np.fft.rfft(other, n) * np.conj(np.fft.rfft(reference, n)), n)
    window = np.concatenate([corr[-max_lag:], corr[:max_lag + 1]])
    return int(np.argmax(window)) - max_lag


def verify_sync(project, exported, cancel=None) -> dict:
    """Compare the export with the source. Returns {'passed': bool, 'checks': [...]}"""
    src, out = project.info, media.probe(exported)
    checks = []

    def check(name, original, result, ok):
        checks.append({"check": name, "original": str(original), "exported": str(result),
                       "passed": bool(ok)})

    if out.video is None:
        check("Video stream present", "yes", "no", False)
        return {"passed": False, "checks": checks}
    a = _video_hash(project.source, src.video["index"], cancel)
    b = _video_hash(exported, out.video["index"], cancel)
    check("Video stream data identical", a[-12:], b[-12:], a == b)
    pts_a, dur_a = _video_packets(project.source, src)
    pts_b, dur_b = _video_packets(exported, out)
    worst = float(np.abs(pts_a - pts_b).max()) if len(pts_a) == len(pts_b) and len(pts_a) else 9.0
    check("Video frame timestamps", f"{len(pts_a)} frames",
          f"{len(pts_b)} frames, max shift {worst * 1000:.2f} ms", worst <= 0.0015)
    check("Video duration", f"{dur_a:.3f} s", f"{dur_b:.3f} s", abs(dur_a - dur_b) <= 0.002)
    fa, fb = media.frame_rate(src.video), media.frame_rate(out.video)
    check("Video frame rate", f"{fa:.4f}", f"{fb:.4f}", abs(fa - fb) < 0.01)

    ordinal = src.audio.index(project.stream)
    if ordinal >= len(out.audio):
        check("Audio stream present", "yes", "no", False)
        return {"passed": False, "checks": checks}
    new = out.audio[ordinal]
    start_a, start_b = project.data["start_offset"], media.audio_start(out, new)
    padded = out.format_name.startswith("mov") and abs(start_b) <= 0.0025 < start_a
    check("Audio start", f"{start_a:.4f} s",
          f"{start_b:.4f} s" + (" + leading silence" if padded else ""),
          padded or abs(start_a - start_b) <= 0.0025)
    with tempfile.TemporaryDirectory(dir=app_dir() / "cache") as tmp:
        decoded = Path(tmp) / "decoded.wav"
        rate = project.data["sample_rate"]
        media.ffmpeg(["-i", exported, "-map", f"0:{new['index']}", "-ar", str(rate),
                      "-c:a", "pcm_f32le", "-rf64", "auto", decoded], cancel, "Audio decoding")
        n_enh = sf.info(project.enhanced).frames
        n_dec = sf.info(decoded).frames
        # Sample index in the decoded track that should hold enhanced sample 0.
        shift = round((start_a - start_b) * rate)
        check("Enhanced vs original sample count", project.data["samples"], n_enh,
              n_enh == project.data["samples"])
        # Lossy codecs may pad the end by up to a couple of frames.
        check("Exported audio duration", f"{n_enh / rate:.3f} s",
              f"{(n_dec - shift) / rate:.3f} s",
              -0.005 <= (n_dec - shift - n_enh) / rate <= 0.07)
        size = min(rate * 4, n_enh)
        for label, start in (("beginning", 0), ("middle", (n_enh - size) // 2),
                             ("end", n_enh - size)):
            ref, _ = sf.read(project.enhanced, start=start, frames=size, always_2d=True)
            ref = ref.mean(axis=1)
            got = np.zeros(size)
            first = max(0, start + shift)
            skipped = first - (start + shift)
            data, _ = sf.read(decoded, start=min(first, n_dec), frames=size - skipped,
                              always_2d=True)
            got[skipped:skipped + len(data)] = data.mean(axis=1)
            lag = _lag(ref, got, rate // 2)
            text = "silent, not measurable" if lag is None else f"{lag / rate * 1000:+.2f} ms"
            check(f"Audio content alignment ({label})", "0 ms", text,
                  lag is None or abs(lag / rate) <= 0.005)
    return {"passed": all(c["passed"] for c in checks), "checks": checks,
            "note": "These checks compare files. They cannot judge lip-sync by eye: "
                    "play the beginning, middle and end yourself."}
