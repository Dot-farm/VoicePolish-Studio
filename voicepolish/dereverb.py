"""Room-echo reduction with single-channel WPE (weighted prediction error).

A classic signal-processing method, not an AI model. It predicts the late
reflections from earlier sound and subtracts them, so it cannot add or replace
words. The effect is moderate.
"""
import numpy as np
import soundfile as sf

BLOCK_S = 20.0


def _solve(Y, taps, delay, iterations):
    bins, frames = Y.shape
    past = np.zeros((bins, taps, frames), complex)
    for k in range(taps):
        lag = delay + k
        if lag < frames:
            past[:, k, lag:] = Y[:, :frames - lag]
    D = Y
    ridge = np.eye(taps)
    for _ in range(iterations):
        power = np.abs(D) ** 2
        power = np.maximum(power, 1e-3 * power.mean(axis=1, keepdims=True) + 1e-10)
        weighted = past / power[:, None, :]
        R = weighted @ past.conj().transpose(0, 2, 1)
        p = weighted @ Y.conj()[:, :, None]
        R += ridge * (1e-6 * np.trace(R, axis1=1, axis2=2).real[:, None, None] / taps + 1e-10)
        G = np.linalg.solve(R, p)
        D = Y - (G.conj().transpose(0, 2, 1) @ past)[:, 0, :]
    return D


def wpe(x, rate, taps=30, delay=3, iterations=4):
    """Dereverberate a mono float array; the result has the same length."""
    size = 1 << int(np.ceil(np.log2(rate * 0.032)))       # ~32-43 ms window
    hop = size // 4
    if len(x) < size or float(np.abs(x).max(initial=0)) < 1e-5:
        return x.copy()
    window = np.sqrt(np.hanning(size + 1)[:-1])
    padded = np.concatenate([np.zeros(size), x, np.zeros(size + hop)])
    starts = range(0, len(padded) - size + 1, hop)
    Y = np.array([np.fft.rfft(padded[s:s + size] * window) for s in starts]).T   # (bins, frames)
    D = np.concatenate([_solve(Y[i:i + 96], taps, delay, iterations)
                        for i in range(0, len(Y), 96)])   # in batches to save memory
    out = np.zeros(len(padded))
    norm = np.zeros(len(padded))
    for i, s in enumerate(starts):
        out[s:s + size] += np.fft.irfft(D[:, i], size) * window
        norm[s:s + size] += window ** 2
    return (out / np.maximum(norm, 1e-8))[size:size + len(x)].astype(np.float32)


def dereverb_file(src, dst, cancel=None, progress=lambda f: None):
    """Process a file in overlapping blocks; identical length, rate and channels."""
    from .core import Cancelled
    info = sf.info(src)
    rate = info.samplerate
    step, fade = int(BLOCK_S * rate), int(0.5 * rate)
    with sf.SoundFile(src) as f, sf.SoundFile(dst, "w", rate, info.channels,
                                              subtype="FLOAT", format="RF64") as out:
        tail = None
        for start in range(0, info.frames, step):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            progress(start / info.frames)
            f.seek(start)
            data = f.read(step + fade, dtype="float32", always_2d=True)
            done = np.stack([wpe(data[:, c], rate) for c in range(info.channels)], axis=1)
            if tail is not None:
                n = min(len(tail), len(done))
                ramp = np.linspace(0, 1, n, dtype="float32")[:, None]
                done[:n] = tail[:n] * (1 - ramp) + done[:n] * ramp
            out.write(done[:step])
            tail = done[step:]
