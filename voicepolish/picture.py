"""Picture enhancement. Writes a new video; the audio is copied untouched."""
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import numpy as np

from . import media
from .core import AppError, Cancelled, app_dir, find_tool, log
from .models.base import sha256_file
from .project import check_destination

MODEL = Path(__file__).parent / "models" / "realesr-general-x4v3.onnx"
MODEL_SHA = "382ef5fd984a39ada0a22226b10fc35f3727e5f1e56eb99e7d77d4eb86c79802"
MAX_PIXELS = 1280 * 720
TILE, PAD = 384, 12
QUICK = "hqdn3d=1.5:1.5:4:4,scale={w}:{h}:flags=lanczos,unsharp=5:5:0.7:5:5:0"


def plan(path):
    """Return (info, width, height, fps, frame count) as ffmpeg will decode it."""
    info = media.probe(path)
    v = info.video
    if v is None:
        raise AppError("This file has no video.")
    w, h = int(v["width"]), int(v["height"])
    rotation = next((d["rotation"] for d in v.get("side_data_list", []) if "rotation" in d), 0)
    if abs(int(rotation)) % 180 == 90:
        w, h = h, w
    if w * h > MAX_PIXELS:
        raise AppError("This video is already above 720p. Upscaling it on this kind of "
                       "computer would be extremely slow and gain little.")
    fps = media.frame_rate(v) or 30.0
    return info, w, h, fps, max(1, round(float(v.get("duration", info.duration)) * fps))


def load_model():
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise AppError("AI picture mode needs onnxruntime. Run:\n"
                       ".\\.venv\\Scripts\\python.exe -m pip install onnxruntime==1.20.1") from exc
    if not MODEL.is_file() or sha256_file(MODEL) != MODEL_SHA:
        raise AppError("The picture model is missing or altered. Extract the update again.")
    options = ort.SessionOptions()
    options.enable_cpu_mem_arena = False          # keeps memory low
    options.intra_op_num_threads = os.cpu_count() or 2
    session = ort.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])
    return lambda x: session.run(None, {"x": x})[0]


def upscale2x(model, frame):
    """RGB uint8 (h, w, 3) -> (2h, 2w, 3), tile by tile."""
    h, w = frame.shape[:2]
    out = np.empty((h * 2, w * 2, 3), np.uint8)
    for y in range(0, h, TILE):
        for x in range(0, w, TILE):
            y0, x0 = max(0, y - PAD), max(0, x - PAD)
            part = frame[y0:y + TILE + PAD, x0:x + TILE + PAD]
            big = model(part.astype(np.float32).transpose(2, 0, 1)[None] / 255)[0]
            c, ph, pw = big.shape
            half = big.reshape(c, ph // 2, 2, pw // 2, 2).mean(axis=(2, 4))   # 4x -> 2x
            th, tw = min(TILE, h - y) * 2, min(TILE, w - x) * 2
            top, left = (y - y0) * 2, (x - x0) * 2
            tile = half[:, top:top + th, left:left + tw].transpose(1, 2, 0)
            out[y * 2:y * 2 + th, x * 2:x * 2 + tw] = np.clip(tile * 255 + 0.5, 0, 255)
    return out


def _stop(*procs):
    for p in procs:
        if p and p.poll() is None:
            p.kill()
            p.wait()


def enhance_video(src, dest, use_ai=True, strength=0.7, start=None, seconds=None,
                  compare=False, cancel=None, progress=lambda f, m: None, overwrite=False):
    """Double the picture size. start/seconds make a short preview; compare puts
    the plain version on the left and the enhanced one on the right."""
    info, w, h, fps, total = plan(src)
    dest = check_destination(dest, src, overwrite)
    if dest.suffix.lower() != ".mp4":
        raise AppError("Save the result as .mp4.")
    W, H = (w * 2) // 2 * 2, (h * 2) // 2 * 2
    cut = []
    if seconds:
        cut = ["-ss", f"{start or 0:.3f}", "-t", f"{seconds:.3f}"]
        total = max(1, round(seconds * fps))
    model = load_model() if use_ai else None
    ffmpeg = find_tool("ffmpeg")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    base = f"fps={fps},setpts=PTS-STARTPTS"
    tmp = dest.with_name(f".{uuid.uuid4().hex[:8]}.mp4")
    decoder = encoder = None
    cmd = [ffmpeg, "-v", "error", "-nostdin", "-y"]
    cmd += cut + ["-i", str(src)]
    if use_ai:
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
        graph = (f"[0:v:0]{base},scale={W}:{H}:flags=lanczos,format=gbrp,split[plain][left];"
                 f"[1:v]format=gbrp[ai];[ai][plain]blend=all_mode=normal:all_opacity={strength:.2f}")
    else:
        graph = (f"[0:v:0]{base},split[a][b];[a]scale={W}:{H}:flags=lanczos[left];"
                 f"[b]{QUICK.format(w=W, h=H)}")
    if compare:
        graph += "[right];[left][right]hstack,format=yuv420p[v]"
    else:
        graph += ",format=yuv420p[v];[left]nullsink"
    cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
            "-preset", "medium", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", str(tmp)]
    with tempfile.TemporaryFile(dir=app_dir() / "cache") as errors:
        try:
            encoder = subprocess.Popen(cmd, stdin=subprocess.PIPE if use_ai else subprocess.DEVNULL,
                                       stderr=errors, creationflags=flags)
            began = time.time()
            if use_ai:
                decoder = subprocess.Popen(
                    [ffmpeg, "-v", "error", "-nostdin", *cut, "-i", str(src), "-map", "0:v:0",
                     "-vf", base, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                    stdout=subprocess.PIPE, stderr=errors, creationflags=flags)
                size, done = w * h * 3, 0
                while True:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    raw = decoder.stdout.read(size)
                    if len(raw) < size:
                        break
                    frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
                    encoder.stdin.write(upscale2x(model, frame).tobytes())
                    done += 1
                    left = (time.time() - began) / done * max(0, total - done) / 60
                    progress(min(0.99, done / total),
                             f"Picture: frame {done} of {total}, about {left:.0f} min left")
                encoder.stdin.close()
                if decoder.wait() != 0 or done == 0:
                    raise AppError("The video could not be decoded.")
            while encoder.poll() is None:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                time.sleep(0.2)
            if encoder.returncode != 0:
                raise OSError("encoder failed")
            os.replace(tmp, dest)
        except OSError as exc:
            _stop(decoder, encoder)
            errors.seek(0)
            log.error("picture: %s %s", exc, errors.read()[-3000:])
            raise AppError("Picture processing failed. Check free disk space and the log.") from exc
        finally:
            _stop(decoder, encoder)
            tmp.unlink(missing_ok=True)
    return dest
