# Final report - 0.1.0 (2026-12-23)

**Not yet "done" by the specification:** ClearerVoice has not run with real
weights, and nothing has run on Windows.

## 1. Implemented
Six screens; audio/video import; multi-track choice; real zoomable waveforms;
A/B playback with loudness matching; three presets; WAV/MP3 export; video audio
replacement with stream copy and sync verification; model manager (install,
verify, reinstall/update, delete, activate, resume, SHA-256); projects and
history; cancellation; logging; Windows setup/build scripts and installer file.

## 2. Models
- DeepFilterNet3: integrated and run with real pretrained weights.
- ClearerVoice FRCRN_SE_16K: adapter written; its code path was run with random
  stand-in weights only. The real download and output are untested.

## 3. Model sources
- https://github.com/Rikorose/DeepFilterNet/releases/tag/v0.5.6
- https://huggingface.co/alibabasglab/FRCRN_SE_16K

## 4. Dependencies
requirements.txt, requirements-dev.txt, FFmpeg; ClearerVoice's pinned list is in
voicepolish/models/clearervoice.py (resolves for Windows / Python 3.11).

## 5. Tests executed (Linux, Python 3.13, FFmpeg 6.1)
38 automated tests, all passed: 9 input formats incl. mono/stereo/44.1/16 kHz;
noise reduction; limiter; chunk joins; 200 s recording; export and overwrite
protection; cancel; bad files; waveform accuracy; model install/tamper/no
fallback; sync for MP4, MOV, MKV, WebM, AVI at two offsets; detection of
deliberately late audio; two audio tracks; UI pages, import, enhance, export,
cancel.
Also: real noisy speech (quiet sections about 23 dB quieter, 0-sample offset);
10-minute stereo in 142 s, peak 182 MB, on 2 CPU threads; Linux PyInstaller
build started.
Not tested: Windows, 6 GB hardware, speaker output, video preview picture,
model install through the UI dialog, ClearerVoice real inference and switching.
No formal listening or speech-quality score was done.

## 6. Limitations
See README.md.

## 7-8. Launch and build
See README.md.
