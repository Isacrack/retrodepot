#!/usr/bin/env python3
"""
RetroDepot — Punto de entrada unificado para ejecutable único (Windows.exe / Linux).

Uso:
  RetroDepot                -> Inicia la app web local y abre el navegador automáticamente.
  RetroDepot --desktop      -> Abre la app de escritorio nativa (Tkinter, si está disponible).
  RetroDepot --port 8080    -> Fuerza un puerto concreto.
  RetroDepot --host 0.0.0.0 -> Expone el servidor en la red local.
  RetroDepot --no-browser   -> No abre el navegador automáticamente.
  RetroDepot --portable     -> Guarda la base de datos SQLite junto al ejecutable.
  RetroDepot --version      -> Muestra la versión y sale.
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

APP_VERSION = "1.0.1"


def _setup_paths(portable: bool) -> Path:
    is_frozen = bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))
    bundle_dir = Path(getattr(sys, "_MEIPASS")) if is_frozen else Path(__file__).resolve().parent
    if str(bundle_dir) not in sys.path:
        sys.path.insert(0, str(bundle_dir))
    desk_dir = bundle_dir / "desktop"
    if desk_dir.is_dir() and str(desk_dir) not in sys.path:
        sys.path.insert(0, str(desk_dir))

    if portable:
        exe_parent = Path(sys.executable).resolve().parent if is_frozen else bundle_dir
        os.environ["RETRODEPOT_DATA_DIR"] = str(exe_parent / "retrodepot_data")
    elif is_frozen and not os.environ.get("RETRODEPOT_DATA_DIR"):
        os.environ["RETRODEPOT_DATA_DIR"] = str(Path.home() / ".retrodepot" / "data")
    return bundle_dir


def _pause_on_windows_error() -> None:
    if platform.system() == "Windows":
        try:
            input("\nPulsa Enter para cerrar esta ventana...")
        except EOFError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="RetroDepot",
        description="RetroDepot — Archivo de versiones anteriores de Steam (solo juegos con licencia).",
    )
    parser.add_argument("--desktop", action="store_true", help="Abrir la interfaz nativa Tkinter en lugar de la web.")
    parser.add_argument("--port", type=int, default=None, help="Puerto HTTP local (por defecto 8000, fallback 8000..8020).")
    parser.add_argument("--host", default=None, help="Dirección de escucha (por defecto 127.0.0.1).")
    parser.add_argument("--no-browser", action="store_true", help="No abrir automáticamente el navegador.")
    parser.add_argument("--portable", action="store_true", help="Guardar la base de datos SQLite junto al ejecutable.")
    parser.add_argument("--version", action="store_true", help="Mostrar la versión y salir.")
    args = parser.parse_args()

    if args.version:
        print(f"RetroDepot v{APP_VERSION} ({platform.system()} {platform.machine()})")
        return

    _setup_paths(args.portable)

    if args.desktop:
        try:
            import retrodepot_desktop  # type: ignore[import-not-found]
            retrodepot_desktop.main()
            return
        except Exception as exc:
            print(f"[AVISO] No se pudo abrir la interfaz Tkinter ({exc}). Abriendo interfaz Web...", flush=True)

    if args.port is not None:
        os.environ["PORT"] = str(args.port)
    if args.host:
        os.environ["HOST"] = args.host
    elif not os.environ.get("HOST"):
        os.environ["HOST"] = "127.0.0.1"
    if not args.no_browser and not os.environ.get("OPEN_BROWSER"):
        os.environ["OPEN_BROWSER"] = "1"

    print("========================================================", flush=True)
    print(f"  RetroDepot v{APP_VERSION} — Archivo de versiones de Steam", flush=True)
    print("  Solo metodos oficiales (DepotDownloader / download_depot)", flush=True)
    print("  Pulsa Ctrl+C o cierra esta ventana para detenerlo.", flush=True)
    print("========================================================", flush=True)

    try:
        import server
        print(f"Datos locales (SQLite): {server.DB_PATH}", flush=True)
        server.main()
    except SystemExit as se:
        if se.code not in (0, None):
            _pause_on_windows_error()
        raise
    except Exception as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr, flush=True)
        _pause_on_windows_error()
        sys.exit(1)


if __name__ == "__main__":
    main()
