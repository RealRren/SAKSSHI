# One-command local setup for Windows (PowerShell 5.1+).
# Idempotent, no admin rights, no system packages: it only uses an existing
# Python 3.11+, Node 20+ and ffmpeg, and tells you if one is missing.
$ErrorActionPreference = "Stop"

Set-Location (Join-Path $PSScriptRoot "..")

function Fail($message) {
    Write-Host "ERROR: $message" -ForegroundColor Red
    exit 1
}

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Fail "Python not found. Install Python 3.11+ from python.org (tick 'Add python.exe to PATH')."
}
& $python.Source -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) {
    Fail "Python 3.11+ is required; found $(& $python.Source --version)."
}
Write-Host "Using $(& $python.Source --version) at $($python.Source)"

$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) {
    Fail "npm not found. Install Node 20+ from nodejs.org, then reopen PowerShell."
}
Write-Host "Using Node $(& node --version) / npm $(& npm --version)"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Fail "ffmpeg not found on PATH. Install it (e.g. winget install Gyan.FFmpeg), then reopen PowerShell."
}
if (-not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    Fail "ffprobe not found on PATH. It ships with ffmpeg."
}
Write-Host "Using ffmpeg at $((Get-Command ffmpeg).Source)"

$venvPython = ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creating .venv ..."
    & $python.Source -m venv .venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
        Fail "Could not create the virtual environment."
    }
}

Write-Host "Installing the Python package (with dev extras) ..."
& $venvPython -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed." }
& $venvPython -m pip install --quiet -e ".[dev]"
if ($LASTEXITCODE -ne 0) { Fail "pip install failed." }

Write-Host "Installing and building the web app ..."
Push-Location web
try {
    & npm ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { Fail "npm ci failed." }
    & npm run build
    if ($LASTEXITCODE -ne 0) { Fail "npm run build failed." }
}
finally {
    Pop-Location
}

Write-Host ""
Write-Host "Setup complete. Next:" -ForegroundColor Green
Write-Host ""
Write-Host "  .venv\Scripts\python.exe -m saakshi.serve --port 8000"
Write-Host ""
Write-Host "then open http://127.0.0.1:8000. To use it from a phone on the same Wi-Fi:"
Write-Host ""
Write-Host "  .venv\Scripts\python.exe -m saakshi.serve --host 0.0.0.0 --port 8000"
Write-Host ""
Write-Host "Windows Firewall asks once whether to allow the port; the phone must be on"
Write-Host "the same network. Without GEMINI_API_KEY the model calls fail;"
Write-Host "SAAKSHI_FAKE_LLM=1 serves canned output, clearly marked TEST MODE."
