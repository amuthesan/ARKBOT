#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
envdir="$HOME/Library/Caches/ARKBOT_SIM_2027/py313"
if [[ ! -x "$envdir/bin/python" ]]; then
    if command -v python3.13 >/dev/null; then
        python3.13 -m venv "$envdir"
    else
        python3 -m venv "$envdir"
    fi
fi
if ! "$envdir/bin/python" -c 'import numpy, PySide6.QtWidgets' 2>/dev/null; then
    "$envdir/bin/python" -m pip install -r requirements.txt
fi
if [[ "${1:-}" == "review/drive.py" ]] && ! "$envdir/bin/python" -c 'import pygame' >/dev/null 2>&1; then
    "$envdir/bin/python" -m pip install -r requirements-gamepad.txt || echo 'Gamepad unavailable. Mouse and keyboard remain available.'
fi
if [[ $# -eq 0 ]]; then set -- main.py; fi
exec "$envdir/bin/python" "$@"
