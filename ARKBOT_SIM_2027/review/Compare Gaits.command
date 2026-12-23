#!/bin/zsh
set -eu
cd "$(dirname "$0")/.."
exec "./Start ARKBOT.command" review/footprints.py
