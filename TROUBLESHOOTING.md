# Troubleshooting

Logs: `%LOCALAPPDATA%\VoicePolishStudio\logs\voicepolish.log`

| Problem | Fix |
|---|---|
| "ffmpeg was not found" | `winget install Gyan.FFmpeg`, reopen the app. Or copy ffmpeg.exe and ffprobe.exe into `%LOCALAPPDATA%\VoicePolishStudio\tools`. |
| Model download fails | Check the connection and press Install again; it resumes. |
| "failed its SHA-256 check" | Retry. If it repeats, a proxy or antivirus may be changing the file. |
| DeepFilterNet3 "missing or altered" | Antivirus may have quarantined `deep-filter*.exe`. Restore it, or press Reinstall. |
| Not enough RAM | Close browsers and other large programs. |
| ClearerVoice needs Python | Install Python 3.11, or set the path to python.exe in Settings. |
| ClearerVoice install fails | See the log. It needs internet access to PyPI and Hugging Face. |
| Voice sounds metallic or thin | Use Natural Voice; lower strength and the noise reduction limit. |
| SYNC CHECK FAILED | Do not use the preview. The table shows which check failed. |
| Script "is not digitally signed" | Run it with `powershell -ExecutionPolicy Bypass -File ...`. |
| Windows SmartScreen warns about the installer | The build is not code-signed. |
