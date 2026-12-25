import os
import subprocess
import tempfile

# Keep test data away from the real application folder.
os.environ["VOICEPOLISH_HOME"] = os.environ.get("VOICEPOLISH_TEST_HOME") or tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
import soundfile as sf

from voicepolish import models


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def voice_like(seconds, rate=48000):
    """Synthetic harmonic bursts plus hiss. Not speech; good for plumbing tests."""
    t = np.arange(int(seconds * rate)) / rate
    tone = sum(np.sin(2 * np.pi * 140 * k * t) / k for k in range(1, 12))
    env = (np.sin(2 * np.pi * 1.7 * t) > 0) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.31 * t))
    hiss = np.random.default_rng(0).normal(0, 0.02, len(t))
    return (0.15 * tone * env + hiss).astype("float32")


@pytest.fixture(scope="session")
def dfn():
    model = models.get("deepfilternet3")
    model.install()                 # real download (about 35 MB) and real inference
    return model


@pytest.fixture
def wav(tmp_path):
    path = tmp_path / "in.wav"
    sf.write(path, voice_like(6), 48000, subtype="PCM_16")
    return path
