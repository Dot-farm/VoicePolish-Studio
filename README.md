# VoicePolish Studio

**A local Windows desktop app for cleaning up voice recordings, replacing video audio, and improving video sharpness.**

VoicePolish Studio is designed for creators who want clearer dialogue without sending their recordings to an online service. It combines AI-assisted noise reduction with conventional audio processing, video/audio synchronisation checks, and an optional picture-enhancement workflow.

> **Project status:** Version 0.1.0. Core audio processing and DeepFilterNet3 have been exercised with real model weights. The automated test suite and development work were performed on Linux. The Windows setup, installer, playback and video-preview experience still need broader Windows testing. ClearerVoice has not been verified with its real model weights. See [Known limitations](#known-limitations).

## Features

### Audio Editor

- Import audio files or video files and select the audio track to work on.
- View a zoomable waveform and compare the original and enhanced audio with loudness-matched A/B playback.
- Reduce background noise with **DeepFilterNet3**.
- Choose from four presets:
  - **Natural Voice** — a restrained starting point.
  - **Studio Voice** — stronger cleanup, presence, light bass and compression.
  - **Strong Noise Reduction** — for recordings with more persistent background noise; aggressive settings can sound artificial.
  - **Crisp Creator** — a brighter, more compressed creator-style sound with room-echo reduction enabled.
- Adjust the dry/wet strength, noise-reduction limit, voice clarity, bass, treble, compression, rumble filtering, loudness and peak limiting.
- Export audio as WAV or MP3.

### Room-echo reduction

The app includes a moderate room-echo reduction process based on **weighted prediction error (WPE)**. This is signal processing, not an AI model. It can reduce some late room reflections, but it cannot turn a strongly echoing room into a professional studio or repair every recording.

### Video Editor

- Import a video and choose the audio track to replace.
- Replace the selected track with the enhanced audio.
- Run synchronisation checks before export.
- Export is blocked when a sync check fails.
- The video stream is copied rather than re-encoded during audio replacement. The replacement audio is encoded for the selected container.

Always watch and listen to the beginning, middle and end of the exported video. Automated checks cannot judge lip-sync by eye.

### Picture

The Picture screen creates a **new MP4** with a sharper, double-size picture. It leaves the source file unchanged and copies the source audio stream.

Two modes are available:

- **AI (Real-ESRGAN, very slow):** uses the bundled `realesr-general-x4v3.onnx` model through ONNX Runtime. The model runs on the CPU and processes frames in tiles to limit memory use. A strength control blends the enhanced result with the original.
- **Quick sharpen (not AI, fast):** applies conventional denoising, scaling and sharpening filters.

Use **Preview 4 seconds** before processing the full video. AI picture enhancement can take a long time, especially on older CPUs. The current implementation rejects source videos above 720p because upscaling them on the target class of computer is extremely slow for little expected benefit.

Picture enhancement cannot recreate detail that is absent from a low-resolution or heavily compressed source. Whenever possible, start with the original video file rather than a copy that has been compressed by a messaging app.

## Screenshots

Screenshots can be added to the `assets/` directory and linked here as the interface is documented.

## Requirements

- Windows 10 or Windows 11, 64-bit.
- Python 3.11, 64-bit.
- FFmpeg and FFprobe available on PATH.
- An internet connection for initial Python package setup and AI-model downloads.
- A CPU capable of running the audio and picture-processing workloads.

**Hardware guidance:** 8 GB RAM is a sensible starting point for using the app alongside Windows. It may run on systems with less memory, but close browsers and other memory-heavy applications before processing. AI picture enhancement is CPU-intensive and can be slow on older laptops. Keep enough free disk space for the application, downloaded models, temporary working files and exported media. Processing does not have a fixed storage requirement; it depends heavily on the size and duration of your media.

## Windows installation

### 1. Extract the project

If you downloaded a ZIP archive, right-click it and choose **Extract all**. Do not try to run the app from inside the ZIP.

Open the extracted project folder — the folder that contains `run.py`, `requirements.txt` and the `scripts` directory.

### 2. Install Python and FFmpeg

Open PowerShell in that project folder:

1. Open the folder in File Explorer.
2. Click the address bar, type `powershell`, and press Enter.
3. Run these commands one at a time:

```powershell
winget install Python.Python.3.11
winget install Gyan.FFmpeg
```

If Windows asks you to accept package agreements, review the prompt and confirm. When installation finishes, close PowerShell and open it again in the project folder so the updated PATH is loaded.

You can also install 64-bit Python 3.11 from [python.org](https://www.python.org/downloads/).

### 3. Set up the Python environment

In the new PowerShell window, run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
```

The setup script creates a local `.venv` environment and installs the pinned development requirements. Wait for the **Done** message.

If the script says Python 3.11 cannot be found, check that the Python launcher can see it:

```powershell
py -3.11 --version
```

If FFmpeg is reported missing, install it with WinGet, reopen PowerShell and check:

```powershell
ffmpeg -version
ffprobe -version
```

### 4. Start VoicePolish Studio

From the same project folder, run:

```powershell
.\.venv\Scripts\python.exe run.py
```

The first launch may take a little longer. Keep the PowerShell window open while using the app.

**For later launches:** open PowerShell in the project folder and run only:

```powershell
.\.venv\Scripts\python.exe run.py
```

> **Important:** Run the commands from the folder that contains `run.py`. If PowerShell says that `.venv\Scripts\python.exe` or `scripts\setup_windows.ps1` cannot be found, you are probably in the wrong folder. Use `dir` to check the current folder contents.

## First-time model setup

1. Launch VoicePolish Studio.
2. Open **AI Models**.
3. Find **DeepFilterNet3** and choose **Install**.
4. Wait until its status reads **WORKING**.

DeepFilterNet3 is the recommended model for normal voice cleanup. Model downloads require an internet connection. Once installed, the model is stored in the app's local data directory.

**ClearerVoice is optional and experimental.** Its adapter is present, but inference with the real downloaded weights has not been verified. It also requires substantially more disk space and memory. It is not needed for the standard DeepFilterNet3 workflow.

## How to use it

### Clean a recording or video soundtrack

1. Open **Audio Editor**.
2. Choose **Import** and select an audio file or the video you want to work on.
3. If the video has multiple audio tracks, choose the correct track.
4. Select **Natural Voice** for a conservative first pass, or **Studio Voice** / **Crisp Creator** if you want a stronger creator-style treatment.
5. Click **Enhance** and wait for processing to finish.
6. Use playback and the **A/B** control to compare the original and enhanced sound. Listen on headphones if possible.
7. If the result sounds metallic, watery or over-processed, return to a gentler preset or reduce the processing strength/noise-reduction amount.
8. Export the audio as WAV or MP3 if you only need an audio file.

### Put the enhanced audio back into a video

1. Open **Video Editor**.
2. Choose **Replace Audio** and select the project with the enhanced audio.
3. Review the synchronisation-check table.
4. If any check fails, do not use that export. Investigate the reported problem first.
5. If the checks pass, preview the result and watch/listen at the beginning, middle and end.
6. Choose **Export Video** and save the new file.

The source video is not modified. During audio replacement, the original video stream is copied; the replacement audio is re-encoded. Some data/timecode streams are not retained. Supported output containers are MP4, MOV, MKV, WebM and AVI, using the same container extension as the source.

### Improve the picture

1. Open **Picture**.
2. Choose the video you exported from **Video Editor**.
3. Select **AI (Real-ESRGAN, very slow)** for AI enhancement, or **Quick sharpen (not AI, fast)** for a quicker conventional filter.
4. For AI mode, start with the default strength and use **Preview 4 seconds**.
5. Review the side-by-side preview: the original is on the left and the enhanced result is on the right.
6. If the preview looks good, choose **Enhance whole video** and save the new MP4.

For long AI jobs, plug the laptop into power, close other applications and prevent Windows from going to sleep. The app reports progress and supports cancellation. Picture enhancement creates a separate output file; it does not overwrite the source.

## Where the app stores its data

Application data is stored under:

```text
%LOCALAPPDATA%\VoicePolishStudio
```

This includes downloaded models, projects, history, settings, logs and working/cache files.

The app uses the network for setup dependencies and model downloads. Audio and video processing is performed locally. Uninstalling the application does not automatically delete the application-data folder. To remove downloaded models, projects, settings and logs as well, close the app and delete that folder manually. Back up anything you want to keep first.

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for the issue-by-issue guide.

Common fixes:

| Problem | What to try |
|---|---|
| `scripts\setup_windows.ps1` cannot be found | Open PowerShell in the extracted project folder containing `run.py` and `scripts`. |
| `.venv\Scripts\python.exe` cannot be found | Run the setup script first and wait for **Done**. |
| `ffmpeg was not found` | Install FFmpeg with `winget install Gyan.FFmpeg`, reopen PowerShell and check `ffmpeg -version`. |
| Model download fails | Check your internet connection and retry the model installation. |
| Not enough memory | Close browsers and other large applications; avoid running AI picture enhancement at the same time as other demanding work. |
| Voice sounds metallic or thin | Try Natural Voice, reduce the strength or noise-reduction limit, and compare again. |
| Sync check fails | Do not export or publish that result as final; inspect the failed check and retry. |
| Picture processing is very slow | Try the four-second preview or use Quick sharpen. AI enhancement is CPU-intensive. |

Logs are stored at:

```text
%LOCALAPPDATA%\VoicePolishStudio\logs\voicepolish.log
```

## Development and tests

Install the development dependencies in the virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the automated tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The test suite covers audio processing, model handling, room-echo reduction, picture processing, the UI and video/synchronisation behaviour. Some tests may download model files and therefore require an internet connection.

### Build a Windows installer

Install [Inno Setup](https://jrsoftware.org/isinfo.php), then run:

```powershell
winget install JRSoftware.InnoSetup
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

The repository also includes a GitHub Actions workflow for a Windows build. An installer produced by this project is not code-signed, so Windows SmartScreen may display a warning.

## Known limitations

- Windows setup, packaging, installer behaviour, real audio playback and video preview have not yet had broad Windows validation.
- ClearerVoice's real model weights and inference path are untested. Do not treat it as a verified enhancement option.
- DeepFilterNet3's processing path writes 16-bit PCM internally.
- Strong noise reduction can introduce watery or metallic artefacts. Always listen and compare before exporting.
- WPE room-echo reduction is moderate and cannot remove every reflection.
- Picture AI is CPU-only, slow, and intended for source video at or below 720p. Upscaling cannot restore detail that was never captured.
- Picture enhancement re-encodes video as H.264 MP4 at CRF 18 and copies the audio stream.
- Video audio replacement re-encodes the selected audio track. MP4/MOV use AAC at 256 kb/s, MKV uses FLAC, WebM uses Opus at 160 kb/s, and AVI uses PCM. Video is stream-copied. Data/timecode streams are dropped.
- The audio limiter controls sample peaks, not true peaks.
- Very quiet recordings are limited to at most 30 dB of loudness gain.
- Automated sync checks compare media data and timing; they cannot replace a human lip-sync review.

## Third-party components and licences

VoicePolish Studio uses third-party software and model files. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the current component and licence list. Review the relevant licences before redistributing the application or its bundled model.

## Contributing

Bug reports and focused improvements are welcome. When reporting a problem, include:

- Windows version and Python version.
- The screen and operation where the problem occurred.
- The exact error message.
- Relevant log excerpts (remove personal paths or other private information first).
- Whether the problem reproduces with a short sample file.

Do not upload private recordings, API keys, passwords or other sensitive material in an issue.

## Licence

No project-wide licence is declared in this repository at the time of writing. Third-party component licences are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Do not assume that the project itself is licensed for redistribution until a project licence is added.

---

**VoicePolish Studio** — clearer voice, cleaner edits, and a sharper picture, processed locally.
