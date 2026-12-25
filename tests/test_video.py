import pytest

from conftest import ff
from voicepolish import video
from voicepolish.audio import PRESETS
from voicepolish.media import probe
from voicepolish.project import Project

CASES = {"mp4": ("libx264", "aac"), "mov": ("libx264", "aac"), "mkv": ("libx264", "aac"),
         "webm": ("libvpx", "libopus"), "avi": ("mpeg4", "pcm_s16le")}


def clip(tmp_path, wav, ext, offset):
    v, a = CASES[ext]
    path = tmp_path / f"clip.{ext}"
    ff("-f", "lavfi", "-i", "testsrc=s=160x120:r=30000/1001:d=6.5", "-itsoffset", offset,
       "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", v, "-c:a", a, path)
    return path


@pytest.mark.parametrize("ext", CASES)
@pytest.mark.parametrize("offset", [0, 0.5])
def test_replace_audio_keeps_sync(tmp_path, wav, dfn, ext, offset):
    p = Project.create(clip(tmp_path, wav, ext, offset))
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    out = video.export_video(p, tmp_path / f"out.{ext}")
    report = video.verify_sync(p, out)
    assert report["passed"], [c for c in report["checks"] if not c["passed"]]


def test_verification_detects_late_audio(tmp_path, wav, dfn):
    p = Project.create(clip(tmp_path, wav, "mkv", 0))
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    bad = tmp_path / "bad.mkv"
    ff("-i", p.source, "-i", p.enhanced, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
       "-af", "adelay=80:all=1", "-c:a", "flac", bad)
    assert not video.verify_sync(p, bad)["passed"]


def test_multiple_audio_tracks(tmp_path, wav, dfn):
    src = tmp_path / "two.mp4"
    ff("-f", "lavfi", "-i", "testsrc=s=160x120:r=25:d=6", "-i", wav, "-f", "lavfi", "-i",
       "sine=f=500:d=6", "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264",
       "-c:a", "aac", "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=fra", src)
    p = Project.create(src, audio_ordinal=1)
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    out = video.export_video(p, tmp_path / "out.mp4")
    assert [s["tags"]["language"] for s in probe(out).audio] == ["eng", "fra"]
    assert video.verify_sync(p, out)["passed"]
