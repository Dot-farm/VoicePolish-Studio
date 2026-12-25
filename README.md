# VoicePolish Studio 0.1.0

Cleans up voice recordings on your own computer. It never regenerates speech,
never cuts pauses, never changes speed and never modifies your original file.

## Install and run (Windows 10/11, 64-bit)

1. Install 64-bit Python 3.11 from python.org.
2. Install FFmpeg: `winget install Gyan.FFmpeg`, then open a new terminal.
3. In this folder:
   `powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1`
4. Start: `.\.venv\Scripts\python.exe run.py`
5. Open **AI Models** and install **DeepFilterNet3** (about 26 MB on Windows).

## Using it

- **Audio Editor:** import (or drop) a file, pick a preset, press Enhance.
  Tab switches original/enhanced, Space plays. Export WAV or MP3.
- **Video Editor:** press *Replace Audio* to build a preview and run the sync
  checks, watch the beginning, middle and end, then *Export Video*.
- Export is disabled if a sync check fails.

## Controls

| Control | Kind |
|---|---|
| Noise reduction limit | AI (DeepFilterNet3 only) |
| Strength (dry/wet mix), clarity, EQ, compression, rumble filter, loudness, peak limit | ordinary audio processing |
| Room echo reduction (WPE) | ordinary audio processing, moderate effect |

## Advanced mode (optional, ClearerVoice)

Needs Python 3.9-3.12, about 2.5 GB of disk and 2 GB of free RAM. Install from
**AI Models**. Its output is 16 kHz quality (nothing above 8 kHz).
**It has not yet been run with its real weights; treat it as untested.**

## Build the installer

`winget install JRSoftware.InnoSetup`, then
`powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1`
Or push the project to GitHub and run the `windows-build` workflow.

## Tests

`.\.venv\Scripts\python.exe -m pytest` (downloads DeepFilterNet3 on first run).

## Privacy and data

Everything is in `%LOCALAPPDATA%\VoicePolishStudio` (models, projects, logs,
settings). Network is used only for model and package downloads. Uninstalling
keeps this folder; delete it yourself to remove everything.

## Known limitations

- Windows build, installer, real audio playback and video preview are untested
  (development and tests were on Linux).
- ClearerVoice: untested with real weights.
- DeepFilterNet3 output is 16-bit internally.
- In MP4/MOV, an audio track that started late is written with leading silence.
- The replaced audio track is re-encoded (AAC 256k in MP4/MOV, FLAC in MKV,
  Opus in WebM, PCM in AVI). Video is copied, not re-encoded. Data/timecode
  streams are dropped.
- The limiter limits sample peaks, not true peaks.
- Very quiet recordings get at most 30 dB of loudness gain.
- Heavy noise reduction can sound artificial; compare before exporting.
