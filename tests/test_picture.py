import hashlib
import subprocess
import threading

import pytest

from conftest import ff
from voicepolish import picture
from voicepolish.core import AppError, Cancelled
from voicepolish.media import probe


def audio_hash(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-c", "copy",
                           "-f", "md5", "-"], capture_output=True, check=True).stdout


@pytest.fixture
def clip(tmp_path, wav):
    path = tmp_path / "clip.mp4"
    ff("-f", "lavfi", "-i", "testsrc=s=96x160:r=30:d=2", "-i", wav, "-t", "2", "-c:v", "libx264",
       "-c:a", "aac", path)
    return path


@pytest.mark.parametrize("use_ai", [True, False])
def test_doubles_size_and_keeps_audio(tmp_path, clip, use_ai):
    before = hashlib.sha256(clip.read_bytes()).hexdigest()
    out = picture.enhance_video(clip, tmp_path / "o.mp4", use_ai=use_ai)
    info = probe(out)
    assert (info.video["width"], info.video["height"]) == (192, 320)
    assert info.video["nb_frames"] == probe(clip).video["nb_frames"]
    assert audio_hash(out) == audio_hash(clip)
    assert hashlib.sha256(clip.read_bytes()).hexdigest() == before


def test_preview_is_side_by_side(tmp_path, clip):
    out = picture.enhance_video(clip, tmp_path / "p.mp4", seconds=1, compare=True)
    assert probe(out).video["width"] == 384


def test_cancel_and_protect_source(tmp_path, clip):
    stop = threading.Event()
    stop.set()
    with pytest.raises(Cancelled):
        picture.enhance_video(clip, tmp_path / "c.mp4", cancel=stop)
    assert not list(tmp_path.glob("*c.mp4")) and not list(tmp_path.glob(".*.mp4"))
    with pytest.raises(AppError):
        picture.enhance_video(clip, clip, overwrite=True)
