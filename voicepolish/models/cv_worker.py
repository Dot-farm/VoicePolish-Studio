"""Runs inside the separate ClearerVoice environment. Not imported by the app.

usage: cv_worker.py download <result.json> | cv_worker.py enhance <jobs.json>
The current directory must be the model folder (ClearVoice uses ./checkpoints).
"""
import hashlib
import json
import sys
from pathlib import Path

REPO = "alibabasglab/FRCRN_SE_16K"
CKPT = Path("checkpoints") / "FRCRN_SE_16K"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(result_path):
    from huggingface_hub import HfApi, snapshot_download
    info = HfApi().model_info(REPO, files_metadata=True, token=False)
    snapshot_download(repo_id=REPO, revision=info.sha, local_dir=str(CKPT), token=False)
    files = {}
    for s in info.siblings:
        local = CKPT / s.rfilename
        digest = sha256(local)
        if s.lfs is not None and s.lfs.sha256 != digest:
            local.unlink()
            sys.exit(f"SHA-256 mismatch for {s.rfilename}")
        files[s.rfilename] = digest
    licence = getattr(info.card_data, "license", None) if info.card_data else None
    Path(result_path).write_text(json.dumps(
        {"revision": info.sha, "licence": licence, "files": files}))


def enhance(jobs_path):
    jobs = json.loads(Path(jobs_path).read_text())
    # ClearVoice continues with random weights if a checkpoint is missing: refuse.
    for name, digest in jobs["files"].items():
        if not (CKPT / name).is_file() or sha256(CKPT / name) != digest:
            sys.exit(f"Checkpoint file missing or altered: {name}")
    import numpy as np
    import soundfile as sf
    from clearvoice import ClearVoice
    model = ClearVoice(task="speech_enhancement", model_names=["FRCRN_SE_16K"])
    for src, dst in jobs["pairs"]:
        data, rate = sf.read(src, dtype="float32", always_2d=True)
        channels = []
        for c in range(data.shape[1]):          # the model is mono
            mono = str(Path(dst).with_suffix(f".c{c}.wav"))
            sf.write(mono, data[:, c], rate, subtype="PCM_16")
            out = np.asarray(model(input_path=mono, online_write=False), dtype="float32")
            out = out.reshape(-1)[:len(data)]
            channels.append(np.pad(out, (0, len(data) - len(out))))
            Path(mono).unlink()
        sf.write(dst, np.stack(channels, axis=1), rate, subtype="FLOAT")
        print("done", flush=True)


if __name__ == "__main__":
    {"download": download, "enhance": enhance}[sys.argv[1]](sys.argv[2])
