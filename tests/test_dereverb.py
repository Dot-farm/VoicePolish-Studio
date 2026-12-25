import numpy as np
import soundfile as sf

from conftest import voice_like
from voicepolish.audio import PRESETS, Settings
from voicepolish.dereverb import dereverb_file, wpe
from voicepolish.project import Project


def test_reduces_artificial_echo():
    x = np.random.default_rng(3).normal(0, 0.1, 48000).astype("float32")
    x[24000:] = 0
    y = x.copy()
    y[4800:] += 0.6 * x[:-4800]                    # one reflection after 100 ms
    z = wpe(y, 16000 * 3)
    assert len(z) == len(y)
    assert np.sum((z - x) ** 2) < 0.8 * np.sum((y - x) ** 2)


def test_blocks_keep_length_and_silence(tmp_path):
    src, dst = tmp_path / "s.wav", tmp_path / "d.wav"
    x = np.stack([voice_like(21), np.zeros(21 * 48000, "float32")], axis=1)
    sf.write(src, x, 48000, subtype="FLOAT")
    dereverb_file(src, dst)
    y = sf.read(dst)[0]
    assert y.shape == x.shape and np.abs(y[:, 1]).max() == 0 and np.isfinite(y).all()


def test_off_by_default_and_works_in_pipeline(wav, dfn):
    assert not Settings().dereverb and not PRESETS["Natural Voice"].dereverb
    p = Project.create(wav)
    p.enhance(PRESETS["Crisp Creator"], "deepfilternet3")
    assert sf.info(p.enhanced).frames == sf.info(p.original).frames
