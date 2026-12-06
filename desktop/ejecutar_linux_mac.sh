#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] Necesitas Python 3 instalado (con soporte tkinter)."
  exit 1
fi
exec python3 retrodepot_desktop.py
