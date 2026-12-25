"""DeepFilterNet3 through the official `deep-filter` program (model embedded)."""
import os
import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

from ..core import AppError, run
from .base import Engine, ModelInfo, sha256_file
from .download import download

VERSION = "0.5.6"
RELEASE = f"https://github.com/Rikorose/DeepFilterNet/releases/download/v{VERSION}/"
# SHA-256 of the official release assets, recorded from GitHub on 2026-12-23.
ASSETS = {
    "nt": (f"deep-filter-{VERSION}-x86_64-pc-windows-msvc.exe",
           "75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915"),
    "posix": (f"deep-filter-{VERSION}-x86_64-unknown-linux-musl",
              "70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da"),
}
PAD = 4800  # silence fed after the audio; -D removes the model delay from the end


class DeepFilterNet3(Engine):
    info = ModelInfo(
        id="deepfilternet3", name="DeepFilterNet3", provider="Rikorose (H. Schröter)",
        description="Primary 48 kHz full-band speech denoiser. CPU only, very light.",
        repository="https://github.com/Rikorose/DeepFilterNet",
        model_card="https://github.com/Rikorose/DeepFilterNet/blob/main/README.md",
        task="speech enhancement", revision=f"v{VERSION}",
        download_mb=26 if os.name == "nt" else 35, disk_mb=40, sample_rate=48000,
        dependencies="none (official standalone program)", cpu=True, ram_gb=0.3,
        licence="MIT or Apache-2.0",
        checksum_note="SHA-256 pinned in the application", attenuation_control=True)

    @property
    def binary(self) -> Path:
        return self.folder / ASSETS[os.name][0]

    def _install(self, progress, cancel):
        name, digest = ASSETS[os.name]
        self.folder.mkdir(parents=True, exist_ok=True)
        if not (self.binary.is_file() and sha256_file(self.binary) == digest):
            download(RELEASE + name, self.binary, digest, progress, cancel)
        self.binary.chmod(0o755)

    def process_files(self, pairs, noise_reduction_db, cancel=None,
                      progress=lambda f, m: None):
        if not self.binary.is_file() or sha256_file(self.binary) != ASSETS[os.name][1]:
            raise AppError("DeepFilterNet3 is missing or has been altered. Reinstall it.")
        for n, (src, dst) in enumerate(pairs):
            progress(n / len(pairs), f"DeepFilterNet3: part {n + 1} of {len(pairs)}")
            src, dst = Path(src), Path(dst)
            data, rate = sf.read(src, dtype="float32", always_2d=True)
            if rate != 48000:
                raise AppError("DeepFilterNet3 requires 48 kHz input.")
            # The program writes 16-bit PCM, so scale down hot audio to avoid clipping.
            peak = float(np.abs(data).max(initial=0))
            scale = min(1.0, 0.98 / peak) if peak else 1.0
            work = dst.parent / "dfn"
            work.mkdir(parents=True, exist_ok=True)
            padded = work / "chunk.wav"
            sf.write(padded, np.concatenate(
                [data * scale, np.zeros((PAD, data.shape[1]), "float32")]), rate, subtype="PCM_16")
            run([self.binary, "-D", "-a", f"{noise_reduction_db:.0f}", "-o", work / "out", padded],
                cancel=cancel, what="DeepFilterNet3 inference")
            out, _ = sf.read(work / "out" / "chunk.wav", dtype="float32", always_2d=True)
            if len(out) < len(data):
                raise AppError("DeepFilterNet3 returned less audio than expected.")
            sf.write(dst, out[:len(data)] / scale, rate, subtype="FLOAT")
            shutil.rmtree(work)
