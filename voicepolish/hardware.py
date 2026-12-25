"""Hardware detection."""
import os
import platform
import shutil

import psutil

from .core import app_dir, run


def available_ram_gb() -> float:
    return psutil.virtual_memory().available / 2**30


def detect() -> dict:
    gpu = "None detected"
    if shutil.which("nvidia-smi"):
        code, out, _ = run(["nvidia-smi", "--query-gpu=name,memory.total",
                            "--format=csv,noheader"], check=False)
        if code == 0 and out.strip():
            gpu = out.strip().splitlines()[0]
    return {
        "Operating system": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "CPU": f"{platform.processor() or platform.machine()}, {os.cpu_count()} threads",
        "Total RAM": f"{psutil.virtual_memory().total / 2**30:.1f} GB",
        "Available RAM": f"{available_ram_gb():.1f} GB",
        "Free storage": f"{shutil.disk_usage(app_dir()).free / 2**30:.1f} GB",
        "GPU": gpu,
        "Inference backends": "CPU (DeepFilterNet3 and ClearerVoice run on CPU)",
    }
