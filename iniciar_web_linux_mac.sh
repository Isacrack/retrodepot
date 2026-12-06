#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] Necesitas Python 3.9+ instalado."
  exit 1
fi
echo "Iniciando RetroDepot Web en http://localhost:8000 ..."
if command -v xdg-open >/dev/null 2>&1; then
  (sleep 1 && xdg-open "http://localhost:8000" >/dev/null 2>&1) &
elif command -v open >/dev/null 2>&1; then
  (sleep 1 && open "http://localhost:8000" >/dev/null 2>&1) &
fi
exec python3 server.py
