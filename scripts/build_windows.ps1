# Builds dist\VoicePolishStudio and, if Inno Setup 6 is installed, the installer.
# Optional: -FfmpegDir C:\path\to\ffmpeg\bin bundles ffmpeg.exe and ffprobe.exe
# (check that build's licence before redistributing it; GPL builds carry GPL duties).
param([string]$FfmpegDir = "", [switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Run scripts\setup_windows.ps1 first." }
if (-not $SkipTests) {
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }
}
$extra = @()
if ($FfmpegDir) {
    $extra += "--add-binary", "$FfmpegDir\ffmpeg.exe;ffmpeg", "--add-binary", "$FfmpegDir\ffprobe.exe;ffmpeg"
}
& $py -m PyInstaller --noconfirm --clean --windowed --name VoicePolishStudio `
    --icon "$PWD\assets\icon.ico" --version-file "$PWD\scripts\version_info.txt" `
    --add-data "$PWD\assets\icon.ico;assets" `
    --add-data "$PWD\voicepolish\models\cv_worker.py;voicepolish\models" `
    --add-data "$PWD\voicepolish\models\realesr-general-x4v3.onnx;voicepolish\models" `
    --specpath build @extra run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
Copy-Item README.md, TROUBLESHOOTING.md, THIRD_PARTY_NOTICES.md dist\VoicePolishStudio\
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc scripts\installer.iss
    if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }
    Write-Host "Installer: dist\VoicePolishStudio-Setup-0.1.0.exe"
} else {
    Write-Warning "Inno Setup 6 not found (winget install JRSoftware.InnoSetup). App folder built only."
}
