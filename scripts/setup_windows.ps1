# Sets up VoicePolish Studio to run from source on Windows 10/11 (64-bit).
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
py -3.11 -c "import sys" 2>$null
if ($LASTEXITCODE -ne 0) { throw "Install 64-bit Python 3.11 from python.org, then run this again." }
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Package installation failed." }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warning "FFmpeg is missing. Install it with:  winget install Gyan.FFmpeg   then open a new terminal."
}
Write-Host "Done. Start the app with:  .\.venv\Scripts\python.exe run.py"
