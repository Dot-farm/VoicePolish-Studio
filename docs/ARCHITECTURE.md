# Architecture and research notes (2026-12-23)

## Layers
`ui/` (PySide6) -> `project.py`, `video.py` -> `models/` adapters, `audio.py`,
`media.py` -> `core.py`. One background job at a time (QThread); FFmpeg and
every model run as separate, cancellable processes.

## Pipeline
extract to float WAV (timestamp gaps filled) -> resample to model rate ->
60 s chunks with 2 s warm-up and 0.1 s crossfade -> resample back -> dry/wet
mix -> tone filters -> loudness gain and limiter -> exact sample-count check.

## Decisions
- **DeepFilterNet3:** official standalone `deep-filter` program, model embedded.
  The `deepfilternet` Python package needs PyTorch and old Python/NumPy; the
  program needs neither, matching the 6 GB target. It writes 16-bit PCM and
  `-D` shortens output, so 0.1 s of silence is appended and then removed.
  Measured offset after this: 0 samples.
- **Checksums:** pinned from the official release assets as first downloaded.
- **ClearerVoice:** own virtual environment. The library carries on with random
  weights if a download fails, so the worker checks file hashes first.
  torch is pinned to 2.5.1 because later versions change `torch.load` defaults.
  The Hugging Face revision is recorded at install, not pre-pinned.
- **SciPy not used;** FFmpeg does the filtering. Hugging Face Hub is only in the
  ClearerVoice environment.
- **AAC and late tracks:** `-itsoffset` in MP4/MOV left the encoder lead-in
  audible (+21 ms). The offset is written as silence instead.

## Adding a model
Subclass `models.base.Engine` (`info`, `_install`, `process_files`) and add it
to `REGISTRY`. It is marked WORKING only after a real inference test.
