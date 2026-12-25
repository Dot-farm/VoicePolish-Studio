"""Memory-bounded audio helpers: chunking, mixing, peaks and post-processing."""
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from .media import ffmpeg

BLOCK = 1 << 18


@dataclass
class Settings:
    strength: float = 0.85          # DSP: dry/wet mix of AI output and original
    noise_reduction_db: float = 24  # AI (DeepFilterNet only): attenuation limit
    clarity_db: float = 0.0         # DSP: presence boost around 3.5 kHz
    loudness_lufs: float | None = -16.0
    peak_db: float = -1.5           # DSP: sample-peak limiter ceiling
    highpass: bool = True           # DSP: 70 Hz rumble filter
    bass_db: float = 0.0
    treble_db: float = 0.0
    compress: bool = False
    dereverb: bool = False          # DSP (WPE): room-echo reduction

    def to_dict(self):
        return asdict(self)


PRESETS = {
    "Natural Voice": Settings(),
    "Studio Voice": Settings(strength=0.95, noise_reduction_db=40, clarity_db=2.0,
                             bass_db=1.0, compress=True),
    "Strong Noise Reduction": Settings(strength=1.0, noise_reduction_db=100,
                                       clarity_db=1.0),
    "Crisp Creator": Settings(strength=0.95, noise_reduction_db=40, clarity_db=3.0, bass_db=1.0,
                              treble_db=2.0, compress=True, dereverb=True, loudness_lufs=-14.0),
}


def process_in_chunks(src, dst, workdir: Path, run_files, chunk_s=60.0, context_s=2.0,
                      fade_s=0.1):
    """Run a file-based model over overlapping chunks and crossfade the joins.

    Each chunk gets `context_s` of earlier audio so the model can settle; that
    part is thrown away. Output has exactly as many samples as the input.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    info = sf.info(src)
    sr, total = info.samplerate, info.frames
    size, context, fade = int(chunk_s * sr), int(context_s * sr), int(fade_s * sr)
    jobs = []
    with sf.SoundFile(src) as f:
        for n, start in enumerate(range(0, total, size)):
            lead = min(context, start)
            f.seek(start - lead)
            data = f.read(lead + size + fade, dtype="float32", always_2d=True)
            inp = workdir / f"in_{n:05d}.wav"
            sf.write(inp, data, sr, subtype="FLOAT")
            jobs.append((inp, workdir / "out" / inp.name, start, lead))
    (workdir / "out").mkdir(exist_ok=True)
    run_files([(a, b) for a, b, _, _ in jobs])
    with sf.SoundFile(dst, "w", sr, info.channels, subtype="FLOAT", format="RF64") as out:
        tail = None
        for inp, outp, start, lead in jobs:
            data, rate = sf.read(outp, dtype="float32", always_2d=True)
            expected = sf.info(inp).frames
            if rate != sr or len(data) != expected:
                raise ValueError(f"model returned {len(data)} samples, expected {expected}")
            data = data[lead:].copy()
            if tail is not None:
                n = min(len(tail), len(data))
                ramp = np.linspace(0, 1, n, dtype="float32")[:, None]
                data[:n] = tail[:n] * (1 - ramp) + data[:n] * ramp
            body = data[:size]
            out.write(body)
            tail = data[size:]
    shutil.rmtree(workdir, ignore_errors=True)


def mix(original, processed, dst, strength: float):
    """dst = strength*processed + (1-strength)*original, fitted to original length.

    Padding/trimming here only absorbs resampler rounding at the very end.
    """
    info = sf.info(original)
    with sf.SoundFile(original) as a, sf.SoundFile(processed) as b, sf.SoundFile(
            dst, "w", info.samplerate, info.channels, subtype="FLOAT", format="RF64") as out:
        while True:
            x = a.read(BLOCK, dtype="float32", always_2d=True)
            if not len(x):
                break
            y = b.read(len(x), dtype="float32", always_2d=True)
            if len(y) < len(x):
                y = np.concatenate([y, np.zeros((len(x) - len(y), x.shape[1]), "float32")])
            out.write(strength * y + (1 - strength) * x)


def loudness(path, cancel=None) -> float | None:
    """Integrated loudness in LUFS (EBU R128); None for near-silence."""
    _, _, err = ffmpeg(["-i", path, "-af", "ebur128=framelog=verbose", "-f", "null", "-"],
                       cancel, "Loudness measurement")
    found = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", err)
    value = float(found[-1]) if found else None
    return None if value is None or value <= -69 else value


def post_process(src, dst, s: Settings, workdir: Path, cancel=None):
    """Ordinary DSP (not AI): filters, EQ, compression, loudness gain and limiter."""
    info = sf.info(src)
    tone = []
    if s.highpass:
        tone.append("highpass=f=70")
    if s.clarity_db:
        tone.append(f"equalizer=f=3500:t=q:w=1.0:g={s.clarity_db}")
    if s.bass_db:
        tone.append(f"bass=g={s.bass_db}:f=180")
    if s.treble_db:
        tone.append(f"treble=g={s.treble_db}:f=7000")
    if s.compress:
        tone.append("acompressor=threshold=-20dB:ratio=2.5:attack=15:release=200")
    toned = workdir / "toned.wav"
    ffmpeg(["-i", src, "-af", ",".join(tone) or "anull", "-c:a", "pcm_f32le",
            "-rf64", "auto", toned], cancel, "Tone processing")
    final = []
    if s.loudness_lufs is not None:
        measured = loudness(toned, cancel)
        if measured is not None:
            gain = max(-30.0, min(30.0, s.loudness_lufs - measured))
            final.append(f"volume={gain:.2f}dB")
    limit = 10 ** (min(s.peak_db, -0.1) / 20)
    final.append(f"alimiter=limit={limit:.6f}:level=false:latency=1")
    final.append(f"apad=whole_len={info.frames},atrim=end_sample={info.frames}")
    ffmpeg(["-i", toned, "-af", ",".join(final), "-ar", str(info.samplerate),
            "-c:a", "pcm_f32le", "-rf64", "auto", dst], cancel, "Loudness and limiting")
    toned.unlink(missing_ok=True)


class Peaks:
    """Min/max envelope of the real samples for waveform drawing."""
    STEP = 256

    def __init__(self, path):
        self.path = str(path)
        info = sf.info(self.path)
        self.rate, self.frames = info.samplerate, info.frames
        lows, highs = [], []
        for block in sf.blocks(self.path, blocksize=self.STEP * 1024, dtype="float32",
                               always_2d=True):
            lo, hi = block.min(axis=1), block.max(axis=1)
            edges = np.arange(0, len(lo), self.STEP)
            lows.append(np.minimum.reduceat(lo, edges))
            highs.append(np.maximum.reduceat(hi, edges))
        self.low = np.concatenate(lows) if lows else np.zeros(1, "float32")
        self.high = np.concatenate(highs) if highs else np.zeros(1, "float32")

    def columns(self, start: int, end: int, width: int):
        """Return (low, high) arrays with one entry per screen column."""
        start, end = max(0, start), min(self.frames, end)
        if width < 1 or end <= start:
            return np.zeros(0), np.zeros(0)
        if (end - start) / width < self.STEP:      # zoomed in: use raw samples
            data, _ = sf.read(self.path, start=start, stop=end, dtype="float32",
                              always_2d=True)
            lo, hi = data.min(axis=1), data.max(axis=1)
        else:
            a, b = start // self.STEP, max(start // self.STEP + 1, end // self.STEP)
            lo, hi = self.low[a:b], self.high[a:b]
        edges = np.linspace(0, len(lo), width + 1)[:-1].astype(int)
        return np.minimum.reduceat(lo, edges), np.maximum.reduceat(hi, edges)
