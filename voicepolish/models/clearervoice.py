"""Optional ClearerVoice FRCRN_SE_16K in its own virtual environment."""
import json
import os
import shutil
import tempfile
from pathlib import Path

from ..core import AppError, app_dir, load_settings, log, run
from .base import Engine, ModelInfo

# torch 2.5.1: from 2.6 torch.load defaults to weights_only=True, which this code predates.
REQUIREMENTS = ["clearvoice==0.1.2", "torch==2.5.1", "torchaudio==2.5.1",
                "torchvision==0.20.1", "huggingface-hub==0.27.0"]
WORKER = Path(__file__).with_name("cv_worker.py")


def find_python(cancel=None) -> list:
    """A real Python 3.9-3.12 (the packaged .exe cannot create environments)."""
    custom = load_settings().get("python_path")
    candidates = [[custom]] if custom else []
    if os.name == "nt":
        candidates += [["py", f"-3.{v}"] for v in (11, 12, 10, 9)]
    candidates += [[f"python3.{v}"] for v in (11, 12, 10, 9)] + [["python"]]
    for cmd in candidates:
        if not shutil.which(cmd[0]):
            continue
        code, out, _ = run(cmd + ["-c", "import sys;print(sys.version_info[1],sys.version_info[0])"],
                           cancel=cancel, check=False)
        parts = out.split()
        if code == 0 and len(parts) == 2 and parts[1] == "3" and 9 <= int(parts[0]) <= 12:
            return cmd
    raise AppError("ClearerVoice needs Python 3.9 to 3.12. Install Python 3.11 from "
                   "python.org, or set its path in Settings.")


class ClearerVoiceFRCRN(Engine):
    info = ModelInfo(
        id="frcrn_se_16k", name="ClearerVoice FRCRN_SE_16K", provider="Alibaba Speech Lab",
        description="Optional 16 kHz enhancer for comparison. Output has no content above 8 kHz.",
        repository="https://github.com/modelscope/ClearerVoice-Studio",
        model_card="https://huggingface.co/alibabasglab/FRCRN_SE_16K",
        task="speech enhancement", revision="resolved and recorded at install",
        download_mb=600, disk_mb=2500, sample_rate=16000,
        dependencies="separate environment: PyTorch 2.5.1, clearvoice 0.1.2", cpu=True,
        ram_gb=2.0, licence="Apache-2.0",
        checksum_note="SHA-256 checked against Hugging Face file metadata",
        attenuation_control=False)

    @property
    def python(self) -> Path:
        return self.folder / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def _install(self, progress, cancel):
        self.folder.mkdir(parents=True, exist_ok=True)
        base = find_python(cancel)
        progress(0.05, "Creating the separate environment")
        run(base + ["-m", "venv", self.folder / "venv"], cancel=cancel, what="Environment setup")
        progress(0.1, "Installing PyTorch and ClearVoice (large download, please wait)")
        run([self.python, "-m", "pip", "install", "--disable-pip-version-check", *REQUIREMENTS],
            cancel=cancel, what="ClearerVoice dependency installation")
        progress(0.7, "Downloading model weights from Hugging Face")
        run([self.python, WORKER, "download", self.folder / "manifest.json"], cwd=self.folder,
            cancel=cancel, what="ClearerVoice model download")

    def process_files(self, pairs, noise_reduction_db, cancel=None,
                      progress=lambda f, m: None):
        self.check_memory()
        try:
            files = json.loads((self.folder / "manifest.json").read_text())["files"]
        except (OSError, ValueError, KeyError) as exc:
            raise AppError("ClearerVoice is not installed completely. Reinstall it.") from exc
        progress(0.0, "ClearerVoice: loading model and enhancing")
        with tempfile.TemporaryDirectory(dir=app_dir() / "cache") as tmp:
            jobs = Path(tmp) / "jobs.json"
            jobs.write_text(json.dumps({"files": files,
                                        "pairs": [[str(a), str(b)] for a, b in pairs]}))
            run([self.python, WORKER, "enhance", jobs], cwd=self.folder, cancel=cancel,
                what="ClearerVoice inference")
        if not all(Path(b).is_file() for _, b in pairs):
            log.error("ClearerVoice produced no output")
            raise AppError("ClearerVoice produced no output.")
