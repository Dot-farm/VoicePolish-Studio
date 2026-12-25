"""Common adapter interface for every enhancement model."""
import hashlib
import json
import shutil
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from ..core import AppError, app_dir, log, write_json
from ..hardware import available_ram_gb

NOT_INSTALLED, UNVERIFIED, WORKING, FAILED = "NOT INSTALLED", "UNVERIFIED", "WORKING", "FAILED"


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    provider: str
    description: str
    repository: str
    model_card: str
    task: str
    revision: str
    download_mb: int
    disk_mb: int
    sample_rate: int
    dependencies: str
    cpu: bool
    ram_gb: float
    licence: str
    checksum_note: str
    attenuation_control: bool


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Engine(ABC):
    info: ModelInfo

    @property
    def folder(self) -> Path:
        return app_dir() / "models" / self.info.id

    def state(self) -> dict:
        try:
            return json.loads((self.folder / "state.json").read_text("utf-8"))
        except (OSError, ValueError):
            return {"status": NOT_INSTALLED}

    def set_state(self, status: str, **extra):
        self.folder.mkdir(parents=True, exist_ok=True)
        write_json(self.folder / "state.json",
                   {"status": status, "revision": self.info.revision, **extra})

    @property
    def status(self) -> str:
        return self.state().get("status", NOT_INSTALLED)

    def check_requirements(self):
        free = shutil.disk_usage(app_dir()).free / 2**20
        if free < self.info.disk_mb * 1.5:
            raise AppError(f"Not enough disk space: about {self.info.disk_mb} MB needed.")
        self.check_memory()

    def check_memory(self):
        ram = available_ram_gb()
        if ram < self.info.ram_gb:
            raise AppError(f"{self.info.name} needs about {self.info.ram_gb} GB of free RAM; "
                           f"{ram:.1f} GB is free. Close other programs and try again.")

    def require_working(self):
        if self.status != WORKING:
            raise AppError(f"{self.info.name} is not ready ({self.status}). "
                           "Install or verify it on the AI Models page.")

    def install(self, progress=lambda f, m: None, cancel=None):
        self.check_requirements()
        try:
            self._install(progress, cancel)
            self.verify(progress, cancel)
        except AppError:
            raise
        except Exception as exc:
            log.exception("install failed")
            raise AppError(f"{self.info.name} installation failed: {exc}") from exc

    def verify(self, progress=lambda f, m: None, cancel=None):
        """Real inference on white noise; only a real reduction marks it WORKING."""
        progress(0.95, "Running a real inference test")
        with tempfile.TemporaryDirectory(dir=app_dir() / "cache") as tmp:
            src, dst = Path(tmp) / "test.wav", Path(tmp) / "out.wav"
            noise = np.random.default_rng(1).normal(0, 0.05, self.info.sample_rate * 3)
            sf.write(src, noise.astype("float32"), self.info.sample_rate, subtype="FLOAT")
            try:
                self.process_files([(src, dst)], noise_reduction_db=100, cancel=cancel)
                out, rate = sf.read(dst, dtype="float32")
                before = float(np.sqrt(np.mean(noise ** 2)))
                after = float(np.sqrt(np.mean(out ** 2)))
                if (rate != self.info.sample_rate or len(out) != len(noise)
                        or not np.isfinite(out).all() or after > before * 0.5):
                    raise AppError("The inference test produced invalid output.")
            except Exception as exc:
                self.set_state(FAILED, error=str(exc))
                raise
        self.set_state(WORKING, test_reduction_db=round(20 * np.log10(before / max(after, 1e-9)), 1))
        progress(1.0, "Model verified")

    def uninstall(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    @abstractmethod
    def _install(self, progress, cancel): ...

    @abstractmethod
    def process_files(self, pairs, noise_reduction_db: float, cancel=None,
                      progress=lambda f, m: None):
        """Enhance [(input_wav, output_wav)] at info.sample_rate, keeping length."""
