import hashlib
import threading

import numpy as np
import pytest
import soundfile as sf

from conftest import ff, voice_like
from voicepolish.audio import PRESETS, Peaks, Settings, process_in_chunks
from voicepolish.core import AppError, Cancelled
from voicepolish.media import probe
from voicepolish.project import Project


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make(tmp_path, wav, name, *args):
    path = tmp_path / name
    ff("-i", wav, *args, path)
    return path


@pytest.mark.parametrize("name,args", [
    ("mono.wav", []), ("stereo.wav", ["-ac", "2"]), ("r44.wav", ["-ar", "44100"]),
    ("r16.wav", ["-ar", "16000"]), ("a.mp3", []), ("a.flac", []), ("a.m4a", []), ("a.ogg", []),
    ("a.aac", [])])
def test_enhance_formats(tmp_path, wav, dfn, name, args):
    src = make(tmp_path, wav, name, *args)
    before = digest(src)
    p = Project.create(src)
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    a, b = sf.info(p.original), sf.info(p.enhanced)
    assert (a.frames, a.samplerate, a.channels) == (b.frames, b.samplerate, b.channels)
    assert np.abs(sf.read(p.enhanced)[0]).max() <= 10 ** (-1.5 / 20) + 0.01
    assert digest(src) == before


def test_noise_is_reduced_and_speech_kept_aligned(tmp_path, wav, dfn):
    p = Project.create(wav)
    p.enhance(Settings(strength=1, noise_reduction_db=100, loudness_lufs=None, highpass=False),
              "deepfilternet3")
    x, y = sf.read(p.original)[0], sf.read(p.enhanced)[0]
    gap = slice(int(0.35 * 48000), int(0.55 * 48000))       # a pause between bursts
    assert np.std(y[gap]) < 0.5 * np.std(x[gap])


def test_loudness_and_clipping(tmp_path, dfn):
    path = tmp_path / "hot.wav"
    sf.write(path, np.clip(voice_like(6) * 6, -1, 1), 48000)
    p = Project.create(path)
    p.enhance(PRESETS["Studio Voice"], "deepfilternet3")
    assert np.abs(sf.read(p.enhanced)[0]).max() < 0.99


@pytest.mark.parametrize("seconds", [0.3, 9.99, 10.0, 25.3])
def test_chunking_is_transparent(tmp_path, seconds):
    """With an identity model every join must be sample-exact."""
    src, dst = tmp_path / "s.wav", tmp_path / "d.wav"
    x = voice_like(seconds)
    sf.write(src, x, 48000, subtype="FLOAT")

    def identity(pairs):
        for a, b in pairs:
            sf.write(b, sf.read(a, dtype="float32")[0], 48000, subtype="FLOAT")

    process_in_chunks(src, dst, tmp_path / "work", identity, chunk_s=10)
    np.testing.assert_allclose(sf.read(dst, dtype="float32")[0], x, atol=1e-6)


def test_long_recording_chunk_boundaries(tmp_path, dfn):
    path = tmp_path / "long.wav"
    sf.write(path, voice_like(200), 48000)                  # crosses three chunk joins
    p = Project.create(path)
    p.enhance(Settings(loudness_lufs=None), "deepfilternet3")
    x, y = sf.read(p.original)[0], sf.read(p.enhanced)[0]
    assert len(x) == len(y)
    for join in (60, 120, 180):
        s = slice(join * 48000 - 4800, join * 48000 + 9600)
        assert np.abs(np.diff(y[s])).max() <= np.abs(np.diff(x[s])).max() * 1.5


def test_export_and_no_overwrite(tmp_path, wav, dfn):
    p = Project.create(wav)
    with pytest.raises(AppError):
        p.export_audio(tmp_path / "early.wav")
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    for name in ("o.wav", "o.mp3"):
        p.export_audio(tmp_path / name)
        assert probe(tmp_path / name).duration == pytest.approx(6, abs=0.06)
    with pytest.raises(AppError):
        p.export_audio(tmp_path / "o.wav")
    with pytest.raises(AppError):
        p.export_audio(wav, overwrite=True)
    assert Project.open(p.folder).data["model"] == "deepfilternet3"


def test_cancel_keeps_previous_result(wav, dfn):
    p = Project.create(wav)
    p.enhance(PRESETS["Natural Voice"], "deepfilternet3")
    before = digest(p.enhanced)
    stop = threading.Event()
    stop.set()
    with pytest.raises(Cancelled):
        p.enhance(PRESETS["Studio Voice"], "deepfilternet3", stop)
    assert digest(p.enhanced) == before
    assert not (p.folder / "work").exists()


def test_bad_media(tmp_path):
    for name in ("broken.wav", "x.txt"):
        (tmp_path / name).write_text("not media")
        with pytest.raises(AppError):
            probe(tmp_path / name)


def test_peaks_match_samples(wav):
    peaks = Peaks(wav)
    x = sf.read(wav)[0]
    lo, hi = peaks.columns(0, peaks.frames, 500)
    assert hi.max() == pytest.approx(x.max()) and lo.min() == pytest.approx(x.min())
    lo, hi = peaks.columns(1000, 1100, 100)
    np.testing.assert_allclose(hi, x[1000:1100], atol=1e-6)
