#!/usr/bin/env bash
# One-command local setup for Linux/macOS (and Git Bash on Windows).
# Idempotent, no admin rights, no system packages: it only uses an existing
# Python 3.11+, Node 20+ and ffmpeg, and tells you if one is missing.
set -euo pipefail

cd "$(dirname "$0")/.."

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

find_python() {
    for candidate in "${PYTHON:-}" python3 python; do
        [ -n "$candidate" ] || continue
        if command -v "$candidate" >/dev/null 2>&1; then
            if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
                command -v "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

PYTHON_BIN="$(find_python)" || fail "Python 3.11+ not found. Install it, or set PYTHON=/path/to/python3.11."
echo "Using $PYTHON_BIN ($("$PYTHON_BIN" --version))"

command -v npm >/dev/null 2>&1 || fail "npm not found. Install Node 20+ (https://nodejs.org)."
echo "Using npm $(npm --version) with Node $(node --version)"

if ! command -v ffmpeg >/dev/null 2>&1; then
    fail "ffmpeg not found on PATH. Install it (https://ffmpeg.org/download.html) and reopen the shell."
fi
command -v ffprobe >/dev/null 2>&1 || fail "ffprobe not found on PATH. It ships with ffmpeg."
echo "Using ffmpeg: $(command -v ffmpeg)"

if [ -x .venv/bin/python ]; then
    VENV_PYTHON=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then
    VENV_PYTHON=.venv/Scripts/python.exe
else
    echo "Creating .venv ..."
    "$PYTHON_BIN" -m venv .venv
    if [ -x .venv/bin/python ]; then
        VENV_PYTHON=.venv/bin/python
    else
        VENV_PYTHON=.venv/Scripts/python.exe
    fi
fi

echo "Installing the Python package (with dev extras) ..."
"$VENV_PYTHON" -m pip install --quiet --upgrade pip
"$VENV_PYTHON" -m pip install --quiet -e ".[dev]"

echo "Installing and building the web app ..."
(
    cd web
    npm ci --no-audit --no-fund
    npm run build
)

cat <<EOF

Setup complete. Next:

  $VENV_PYTHON -m saakshi.serve --port 8000

then open http://127.0.0.1:8000. To use it from a phone on the same Wi-Fi:

  $VENV_PYTHON -m saakshi.serve --host 0.0.0.0 --port 8000

(reads clips with ffmpeg, so keep it on the machine running the server).
Without GEMINI_API_KEY the model calls fail; SAAKSHI_FAKE_LLM=1 serves canned
output for trying the UI, clearly marked TEST MODE.
EOF
