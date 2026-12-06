#!/usr/bin/env python3
"""
RetroDepot Desktop — App nativa (Windows / Linux / Steam Deck / macOS)
para descargar versiones anteriores de juegos de Steam DE TU PROPIEDAD.

Usa exclusivamente:
  - Consola oficial de Steam (`steam://open/console` + `download_depot`)
  - SteamRE/DepotDownloader (cliente oficial de código abierto)

Sin dependencias externas: solo Python 3 estándar + Tkinter.
Ninguna contraseña de Steam se almacena ni se envía fuera de Valve/DepotDownloader.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "RetroDepot Desktop · Versiones anteriores de Steam"
USER_AGENT = "RetroDepot-Desktop/1.0"
GITHUB_DD_API = "https://api.github.com/repos/SteamRE/DepotDownloader/releases/latest"

# Paleta oscura estilo archivo táctico / SteamOS
BG_ROOT = "#0c1117"
BG_PANEL = "#121923"
BG_CARD = "#17202c"
BG_INPUT = "#0f1620"
BORDER = "#243244"
TEXT_MAIN = "#e8f0f8"
TEXT_SUB = "#94a8c0"
TEXT_MUTED = "#64788f"
ACCENT = "#1a9fff"
ACCENT_LIGHT = "#38bdf8"
GREEN = "#34d399"
AMBER = "#f59e0b"
RED = "#fb7185"

LANG_ES = {
    "spanish": "Español",
    "latam": "Español (Latam)",
    "english": "Inglés",
    "french": "Francés",
    "german": "Alemán",
    "italian": "Italiano",
    "portuguese": "Portugués",
    "brazilian": "Portugués (BR)",
    "russian": "Ruso",
    "japanese": "Japonés",
    "koreana": "Coreano",
    "schinese": "Chino (Simp.)",
    "tchinese": "Chino (Trad.)",
    "polish": "Polaco",
}


def fmt_bytes(n: int | float | None) -> str:
    if not n or n <= 0:
        return "—"
    units = ["B", "KB", "MB", "GB", "TB"]
    v = float(n)
    for u in units:
        if v < 1024 or u == units[-1]:
            return f"{v:.2f} {u}" if u in ("GB", "TB") else f"{v:.0f} {u}"
        v /= 1024.0
    return f"{v:.1f} TB"


def fmt_ts(ts: str | int | None) -> str:
    try:
        t = int(ts or 0)
        if t <= 0:
            return "—"
        return time.strftime("%Y-%m-%d", time.gmtime(t))
    except Exception:
        return "—"


def http_get_json(url: str, timeout: int = 12) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def parse_vdf_flat_values(text: str, key: str) -> list[str]:
    return re.findall(rf'"{re.escape(key)}"\s+"([^"]+)"', text, flags=re.IGNORECASE)


def detect_steam_libraries() -> list[Path]:
    """Detecta carpetas steamapps locales en Windows, Linux/Steam Deck y macOS."""
    candidates: list[Path] = []
    sysname = platform.system()
    if sysname == "Windows":
        for env_var in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
            base = os.environ.get(env_var)
            if base:
                candidates.append(Path(base) / "Steam")
        # Registro de Windows (si está disponible)
        try:
            import winreg  # type: ignore

            for hive, sub in [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            ]:
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        val, _ = winreg.QueryValueEx(k, "SteamPath" if hive == winreg.HKEY_CURRENT_USER else "InstallPath")
                        if val:
                            candidates.insert(0, Path(str(val)))
                except OSError:
                    pass
        except ImportError:
            pass
    elif sysname == "Darwin":
        candidates.append(Path.home() / "Library" / "Application Support" / "Steam")
    else:
        candidates.extend(
            [
                Path.home() / ".local" / "share" / "Steam",
                Path.home() / ".steam" / "steam",
                Path.home() / ".steam" / "debian-installation",
                Path.home() / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            ]
        )

    found: list[Path] = []
    seen: set[str] = set()

    def add_lib(p: Path) -> None:
        sa = p if p.name.lower() == "steamapps" else p / "steamapps"
        if sa.is_dir():
            key = str(sa.resolve()).lower()
            if key not in seen:
                seen.add(key)
                found.append(sa)

    for c in candidates:
        add_lib(c)
        vdf = c / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                content = vdf.read_text(encoding="utf-8", errors="replace")
                for raw_path in parse_vdf_flat_values(content, "path"):
                    add_lib(Path(raw_path.replace("\\\\", "\\")))
            except OSError:
                pass
    return found


def read_acf_summary(acf_path: Path) -> dict:
    txt = acf_path.read_text(encoding="utf-8", errors="replace")

    def first(k: str) -> str:
        vals = parse_vdf_flat_values(txt, k)
        return vals[0] if vals else ""

    mode = acf_path.stat().st_mode
    readonly = not bool(mode & stat.S_IWRITE)
    return {
        "path": acf_path,
        "appid": first("appid") or acf_path.stem.replace("appmanifest_", ""),
        "name": first("name") or acf_path.name,
        "installdir": first("installdir"),
        "buildid": first("buildid") or "—",
        "state_flags": first("StateFlags") or "—",
        "auto_update": first("AutoUpdateBehavior") or "0",
        "readonly": readonly,
    }


def set_file_readonly(path: Path, lock: bool) -> None:
    sysname = platform.system()
    if sysname == "Windows":
        subprocess.run(["attrib", "+R" if lock else "-R", str(path)], check=True)
    else:
        os.chmod(path, 0o444 if lock else 0o644)
        if sysname == "Darwin":
            subprocess.run(["chflags", "uchg" if lock else "nouchg", str(path)], check=False)


def default_retrodepot_dir() -> Path:
    if platform.system() == "Windows":
        return Path(r"C:\Games\RetroDepot")
    return Path.home() / "Games" / "RetroDepot"


def sanitize_steam_user(raw: str) -> str:
    return re.sub(r"[^a-z0-9_.\-@]", "", (raw or "").strip().lower())[:64]


def read_saved_steam_cfg(out_dir: Path | None = None) -> dict[str, str]:
    base = out_dir or default_retrodepot_dir()
    cfg = base / "cuenta_steam.cfg"
    data = {"STEAM_USER": "", "SESSION_SAVED": "0", "DD_BIN": "", "CFG_PATH": str(cfg)}
    if not cfg.is_file():
        return data
    try:
        for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip().upper()
            v = v.strip().strip('"')
            if k == "STEAM_USER":
                data["STEAM_USER"] = sanitize_steam_user(v)
            elif k == "SESSION_SAVED":
                data["SESSION_SAVED"] = "1" if v == "1" else "0"
            elif k == "DD_BIN":
                data["DD_BIN"] = v
    except OSError:
        pass
    return data


def write_saved_steam_cfg(out_dir: Path, steam_user: str, session_saved: bool = False, dd_bin: str = "") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = out_dir / "cuenta_steam.cfg"
    clean_user = sanitize_steam_user(steam_user)
    exe_name = "DepotDownloader.exe" if platform.system() == "Windows" else "DepotDownloader"
    bin_path = dd_bin or str(out_dir / "depotdownloader_bin" / exe_name)
    nl = "\r\n" if platform.system() == "Windows" else "\n"
    lines = [
        "# RetroDepot - Configuracion de cuenta Steam (NO contiene contrasena)",
        "# Solo guarda tu usuario en minusculas para reutilizar el token oficial",
        "# revocable de Valve almacenado por DepotDownloader (account.config).",
        f"STEAM_USER={clean_user}",
        f"SESSION_SAVED={'1' if session_saved else '0'}",
        f"DD_BIN={bin_path}",
    ]
    cfg.write_text(nl.join(lines) + nl, encoding="ascii", errors="replace")
    if platform.system() != "Windows":
        try:
            os.chmod(cfg, 0o600)
        except OSError:
            pass
    return cfg


def find_depotdownloader(out_dir: Path | None = None) -> Path | None:
    exe_name = "DepotDownloader.exe" if platform.system() == "Windows" else "DepotDownloader"
    here = Path(__file__).resolve().parent
    cands: list[Path] = []
    if out_dir:
        cands.append(out_dir / "depotdownloader_bin" / exe_name)
    cands.extend([
        default_retrodepot_dir() / "depotdownloader_bin" / exe_name,
        here / "depotdownloader_bin" / exe_name,
        here / exe_name,
        Path.home() / ".retrodepot" / "bin" / exe_name,
    ])
    for cand in cands:
        if cand.is_file():
            return cand
    found = shutil.which(exe_name) or shutil.which("DepotDownloader")
    return Path(found) if found else None


def launch_batch_in_terminal(
    cmd_list: list[list[str]],
    mark_cfg_saved: tuple[Path, str, str] | None = None,
) -> None:
    """Ejecuta TODOS los trabajos de la cola secuencialmente en una terminal interactiva nativa."""
    import shlex

    runs_dir = Path.home() / ".retrodepot" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    sysname = platform.system()

    if sysname == "Windows":
        script = runs_dir / f"run_{stamp}.bat"
        lines = [
            "@echo off",
            "title RetroDepot - Cola de descarga oficial",
            f"echo Ejecutando {len(cmd_list)} trabajo(s) via SteamRE/DepotDownloader...",
            "echo.",
        ]
        for idx, args in enumerate(cmd_list, 1):
            lines.append(f"echo [{idx}/{len(cmd_list)}] Iniciando descarga...")
            lines.append(subprocess.list2cmdline(args))
            lines.append("if errorlevel 1 (")
            lines.append("    echo [ERROR] Este trabajo devolvio un error. Revisa tu licencia o el ManifestID.")
            lines.append("    pause")
            lines.append("    exit /b 1")
            lines.append(")")
            if idx == 1 and mark_cfg_saved:
                cfg_p, s_user, dd_p = mark_cfg_saved
                lines.append(f'(echo # RetroDepot - Configuracion de cuenta Steam ^(NO contiene contrasena^) & echo STEAM_USER={s_user} & echo SESSION_SAVED=1 & echo DD_BIN={dd_p}) > "{cfg_p}"')
                lines.append(f'echo [OK] Sesion guardada en {cfg_p} - ya no pedira QR la proxima vez.')
            lines.append("echo.")
        lines.extend(["echo [LISTO] Toda la cola finalizo correctamente.", "pause"])
        script.write_text("\r\n".join(lines) + "\r\n", encoding="ascii", errors="replace")
        subprocess.Popen(["cmd.exe", "/c", "start", "RetroDepot", "cmd.exe", "/k", f'"{script}"'])
        return

    script = runs_dir / f"run_{stamp}.sh"
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f'echo "Ejecutando {len(cmd_list)} trabajo(s) via SteamRE/DepotDownloader..."',
    ]
    for idx, args in enumerate(cmd_list, 1):
        lines.append('echo ""')
        lines.append(f'echo "[{idx}/{len(cmd_list)}] Iniciando descarga..."')
        lines.append(" ".join(shlex.quote(a) for a in args))
        if idx == 1 and mark_cfg_saved:
            cfg_p, s_user, dd_p = mark_cfg_saved
            lines.append(f'printf "# RetroDepot - Cuenta Steam (sin contrasena)\\nSTEAM_USER=%s\\nSESSION_SAVED=1\\nDD_BIN=%s\\n" {shlex.quote(s_user)} {shlex.quote(dd_p)} > {shlex.quote(str(cfg_p))} && chmod 600 {shlex.quote(str(cfg_p))}')
            lines.append(f'echo "[OK] Sesion guardada en {cfg_p} (ya no pedira QR)."')
    lines.extend(['echo ""', 'echo "[LISTO] Toda la cola finalizo correctamente."', 'read -r -p "Pulsa Enter para cerrar..."'])
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(script, 0o755)

    if sysname == "Darwin":
        cmd = shlex.quote(str(script))
        apple = f'tell application "Terminal" to do script "{cmd.replace(chr(34), chr(92) + chr(34))}"'
        subprocess.Popen(["osascript", "-e", apple])
    else:
        for term, flag in [
            ("konsole", ["-e", str(script)]),
            ("gnome-terminal", ["--", str(script)]),
            ("xfce4-terminal", ["-e", shlex.quote(str(script))]),
            ("xterm", ["-e", str(script)]),
        ]:
            if shutil.which(term):
                subprocess.Popen([term, *flag])
                return
        raise RuntimeError(
            f"No se encontró una terminal gráfica (konsole, gnome-terminal, xterm).\n"
            f"El script quedó listo en: {script}"
        )

class RetroDepotApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1160x760")
        self.minsize(920, 600)
        self.configure(bg=BG_ROOT)

        self.current_app: dict | None = None
        self.current_branch = "public"
        self.depots_raw: list[dict] = []
        self.queue: list[dict] = []
        self.acf_rows: dict[str, dict] = {}
        self.custom_manifests: dict[str, str] = {}

        self._setup_style()
        self._build_ui()
        self.refresh_dd_status()
        self.after(200, self.refresh_local_steam)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=BG_ROOT, foreground=TEXT_MAIN, fieldbackground=BG_INPUT, font=("Segoe UI", 10))
        style.configure("TFrame", background=BG_ROOT)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_ROOT, foreground=TEXT_MAIN)
        style.configure("Sub.TLabel", background=BG_ROOT, foreground=TEXT_SUB, font=("Segoe UI", 9))
        style.configure("Card.TLabel", background=BG_CARD, foreground=TEXT_MAIN)
        style.configure("CardSub.TLabel", background=BG_CARD, foreground=TEXT_SUB, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG_PANEL, foreground=TEXT_MAIN, font=("Segoe UI", 14, "bold"))
        style.configure("Mono.TLabel", background=BG_CARD, foreground=ACCENT_LIGHT, font=("Consolas", 10))

        style.configure("TNotebook", background=BG_ROOT, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG_PANEL, foreground=TEXT_SUB, padding=(16, 9), borderwidth=0, font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", BG_CARD)], foreground=[("selected", ACCENT_LIGHT)])

        style.configure("Accent.TButton", background=ACCENT, foreground="#05131f", padding=(12, 7), borderwidth=0, font=("Segoe UI", 9, "bold"))
        style.map("Accent.TButton", background=[("active", ACCENT_LIGHT), ("disabled", BORDER)])

        style.configure("Ghost.TButton", background=BG_CARD, foreground=TEXT_MAIN, padding=(10, 6), borderwidth=1, bordercolor=BORDER)
        style.map("Ghost.TButton", background=[("active", "#223042")])

        style.configure("TEntry", fieldbackground=BG_INPUT, foreground=TEXT_MAIN, insertcolor=TEXT_MAIN, bordercolor=BORDER, padding=6)
        style.configure("TCombobox", fieldbackground=BG_INPUT, background=BG_CARD, foreground=TEXT_MAIN, arrowcolor=ACCENT_LIGHT, padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", BG_INPUT)], foreground=[("readonly", TEXT_MAIN)])

        style.configure("TCheckbutton", background=BG_CARD, foreground=TEXT_MAIN)
        style.map("TCheckbutton", background=[("active", BG_CARD)])
        style.configure("TRadiobutton", background=BG_CARD, foreground=TEXT_MAIN)
        style.map("TRadiobutton", background=[("active", BG_CARD)])

        style.configure(
            "Treeview",
            background=BG_INPUT,
            foreground=TEXT_MAIN,
            fieldbackground=BG_INPUT,
            rowheight=28,
            borderwidth=0,
            font=("Consolas", 9),
        )
        style.configure("Treeview.Heading", background=BG_PANEL, foreground=TEXT_SUB, font=("Segoe UI", 9, "bold"), borderwidth=0, padding=6)
        style.map("Treeview", background=[("selected", "#1c3b57")], foreground=[("selected", "#ffffff")])

    def _build_ui(self) -> None:
        # Header superior
        header = ttk.Frame(self, style="Panel.TFrame", padding=(18, 12))
        header.pack(fill="x")
        ttk.Label(header, text="RetroDepot Desktop", style="Title.TLabel").pack(side="left")
        ttk.Label(
            header,
            text="  ·  Gestor oficial de versiones anteriores (solo juegos de tu propiedad en Steam)",
            background=BG_PANEL,
            foreground=TEXT_SUB,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(6, 0))

        self.dd_badge = ttk.Label(header, text="DepotDownloader: comprobando...", background=BG_PANEL, foreground=AMBER, font=("Segoe UI", 9, "bold"))
        self.dd_badge.pack(side="right")

        # Notebook principal
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(10, 6))

        self.tab_explore = ttk.Frame(self.nb, padding=12)
        self.tab_queue = ttk.Frame(self.nb, padding=12)
        self.tab_steam = ttk.Frame(self.nb, padding=12)
        self.tab_help = ttk.Frame(self.nb, padding=12)

        self.nb.add(self.tab_explore, text="1. Buscar y Depots")
        self.nb.add(self.tab_queue, text="2. Cola y Descarga (0)")
        self.nb.add(self.tab_steam, text="3. Mi Steam / Bloqueo ACF")
        self.nb.add(self.tab_help, text="4. Guía y Legal")

        self._build_explore_tab()
        self._build_queue_tab()
        self._build_steam_tab()
        self._build_help_tab()

        # Barra de estado
        bar = ttk.Frame(self, style="Panel.TFrame", padding=(14, 6))
        bar.pack(fill="x")
        self.status_var = tk.StringVar(value="Listo. Busca un juego por nombre o escribe su AppID (también funciona con juegos retirados de tu biblioteca).")
        ttk.Label(bar, textvariable=self.status_var, background=BG_PANEL, foreground=TEXT_SUB, font=("Segoe UI", 9)).pack(side="left")

    # ---------------- TAB 1: EXPLORAR ----------------
    def _build_explore_tab(self) -> None:
        top = ttk.Frame(self.tab_explore, style="Card.TFrame", padding=12)
        top.pack(fill="x", pady=(0, 10))

        ttk.Label(top, text="Nombre del juego, AppID o URL de Steam:", style="Card.TLabel").pack(side="left", padx=(0, 8))
        self.search_var = tk.StringVar(value="367520")
        ent = ttk.Entry(top, textvariable=self.search_var, width=42)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ent.bind("<Return>", lambda _e: self.on_search())

        ttk.Button(top, text="Buscar / Cargar", style="Accent.TButton", command=self.on_search).pack(side="left", padx=(0, 6))
        ttk.Button(top, text="Importar lote SteamDB...", style="Ghost.TButton", command=self.open_batch_import_dialog).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="+ Manual", style="Ghost.TButton", command=self.open_manual_entry_dialog).pack(side="left")

        # Chips rápidos
        chips = ttk.Frame(self.tab_explore)
        chips.pack(fill="x", pady=(0, 8))
        ttk.Label(chips, text="Ejemplos:", style="Sub.TLabel").pack(side="left", padx=(0, 6))
        for label, aid in [
            ("Terraria", "105600"),
            ("Among Us", "945360"),
            ("Lethal Company", "1966720"),
            ("ELDEN RING", "1245620"),
            ("Hollow Knight", "367520"),
            ("Cyberpunk 2077", "1091500"),
            ("Skyrim SE", "489830"),
            ("Valheim", "892970"),
        ]:
            ttk.Button(chips, text=label, style="Ghost.TButton", command=lambda a=aid: self.load_app(a)).pack(side="left", padx=2)
        cat_total = len(self._load_local_json("manifests_catalog.json")) or 1126
        ttk.Button(chips, text=f"Catálogo ({cat_total})...", style="Accent.TButton", command=self.open_catalog_dialog).pack(side="left", padx=(6, 2))
        ttk.Button(chips, text="Códigos beta", style="Ghost.TButton", command=self.open_beta_codes_dialog).pack(side="left", padx=2)
        ttk.Button(chips, text="? Cómo buscar versiones", style="Ghost.TButton", command=self.open_find_version_guide_dialog).pack(side="right", padx=2)

        # Panel dividido: resultados (si hay) + detalles del juego
        info = ttk.Frame(self.tab_explore, style="Card.TFrame", padding=12)
        info.pack(fill="x", pady=(0, 10))

        self.app_title_lbl = ttk.Label(info, text="Ningún juego cargado", background=BG_CARD, foreground=TEXT_MAIN, font=("Segoe UI", 12, "bold"))
        self.app_title_lbl.pack(side="left")
        self.app_meta_lbl = ttk.Label(info, text="", style="CardSub.TLabel")
        self.app_meta_lbl.pack(side="left", padx=(12, 0))

        btn_box = ttk.Frame(info, style="Card.TFrame")
        btn_box.pack(side="right")
        self.btn_steamdb = ttk.Button(btn_box, text="Abrir en SteamDB ↗", style="Ghost.TButton", command=self.open_app_steamdb, state="disabled")
        self.btn_steamdb.pack(side="left", padx=3)
        self.btn_pcgw = ttk.Button(btn_box, text="PCGamingWiki ↗", style="Ghost.TButton", command=self.open_app_pcgw, state="disabled")
        self.btn_pcgw.pack(side="left", padx=3)

        # Selector de rama + filtro OS
        controls = ttk.Frame(self.tab_explore, style="Card.TFrame", padding=(12, 8))
        controls.pack(fill="x", pady=(0, 8))
        ttk.Label(controls, text="Rama / Versión:", style="Card.TLabel").pack(side="left", padx=(0, 6))
        self.branch_var = tk.StringVar()
        self.branch_combo = ttk.Combobox(controls, textvariable=self.branch_var, state="readonly", width=34)
        self.branch_combo.pack(side="left", padx=(0, 14))
        self.branch_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_branch_changed())

        ttk.Label(controls, text="SO:", style="Card.TLabel").pack(side="left", padx=(0, 6))
        self.os_filter_var = tk.StringVar(value="todos")
        os_cb = ttk.Combobox(controls, textvariable=self.os_filter_var, state="readonly", width=13, values=["todos", "windows", "linux", "macos", "común"])
        os_cb.pack(side="left", padx=(0, 12))
        os_cb.bind("<<ComboboxSelected>>", lambda _e: self.render_depots())

        self.show_shared_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(controls, text="Mostrar redistribuibles", variable=self.show_shared_var, command=self.render_depots).pack(side="left")

        ttk.Button(controls, text="+ Añadir rama completa", style="Ghost.TButton", command=self.add_branch_to_queue).pack(side="right")

        # Tabla de depots
        cols = ("depot", "os", "lang", "role", "dl", "size", "manifest")
        self.depot_tree = ttk.Treeview(self.tab_explore, columns=cols, show="headings", selectmode="extended")
        headings = [
            ("depot", "DepotID", 95),
            ("os", "SO / Arq.", 105),
            ("lang", "Idioma", 115),
            ("role", "Tipo", 140),
            ("dl", "Descarga", 95),
            ("size", "En disco", 95),
            ("manifest", "ManifestID (doble clic para editar)", 260),
        ]
        for cid, txt, w in headings:
            self.depot_tree.heading(cid, text=txt)
            self.depot_tree.column(cid, width=w, anchor="w" if cid in ("role", "manifest", "lang") else "center")

        sb = ttk.Scrollbar(self.tab_explore, orient="vertical", command=self.depot_tree.yview)
        self.depot_tree.configure(yscrollcommand=sb.set)
        self.depot_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.depot_tree.bind("<Double-1>", lambda _e: self.edit_selected_manifest())

        # Barra derecha de acciones rápidas para depots
        actions = ttk.Frame(self.tab_explore, style="Card.TFrame", padding=10, width=205)
        actions.pack(side="right", fill="y", padx=(10, 0))
        actions.pack_propagate(False)
        ttk.Label(actions, text="Acciones de Depot", background=BG_CARD, foreground=ACCENT_LIGHT, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        ttk.Button(actions, text="+ Añadir seleccionados", style="Accent.TButton", command=self.add_selected_depots).pack(fill="x", pady=4)
        ttk.Button(actions, text="Editar ManifestID...", style="Ghost.TButton", command=self.edit_selected_manifest).pack(fill="x", pady=4)
        ttk.Button(actions, text="Historial en SteamDB ↗", style="Ghost.TButton", command=self.open_depot_steamdb).pack(fill="x", pady=4)
        ttk.Button(actions, text="Notas de parches ↗", style="Ghost.TButton", command=self.open_app_patchnotes).pack(fill="x", pady=4)
        ttk.Separator(actions, orient="horizontal").pack(fill="x", pady=12)
        ttk.Label(
            actions,
            text="¿La versión antigua no aparece en las ramas?\n\n1. Selecciona el depot\n2. Pulsa 'Historial en SteamDB'\n3. Copia el ManifestID de la fecha deseada\n4. Haz doble clic en la fila y pégalo.",
            style="CardSub.TLabel",
            wraplength=180,
            justify="left",
        ).pack(anchor="w")

        self.after(150, lambda: self.load_app("105600"))

    # ---------------- TAB 2: COLA Y DESCARGA ----------------
    def _build_queue_tab(self) -> None:
        top = ttk.Frame(self.tab_queue)
        top.pack(fill="both", expand=True)

        # Lista de cola
        q_frame = ttk.Frame(top, style="Card.TFrame", padding=10)
        q_frame.pack(fill="both", expand=True, pady=(0, 10))
        qh = ttk.Frame(q_frame, style="Card.TFrame")
        qh.pack(fill="x", pady=(0, 6))
        ttk.Label(qh, text="Cola de descarga", background=BG_CARD, foreground=TEXT_MAIN, font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Button(qh, text="Vaciar cola", style="Ghost.TButton", command=self.clear_queue).pack(side="right", padx=(4, 0))
        ttk.Button(qh, text="Quitar seleccionado", style="Ghost.TButton", command=self.remove_selected_queue).pack(side="right", padx=(4, 0))
        ttk.Button(qh, text="Importar lote...", style="Ghost.TButton", command=self.open_batch_import_dialog).pack(side="right", padx=(4, 0))
        ttk.Button(qh, text="+ Entrada manual", style="Ghost.TButton", command=self.open_manual_entry_dialog).pack(side="right")

        qcols = ("app", "name", "mode", "depot", "manifest", "dl")
        self.queue_tree = ttk.Treeview(q_frame, columns=qcols, show="headings", height=6)
        for cid, txt, w in [
            ("app", "AppID", 85),
            ("name", "Juego / Etiqueta", 250),
            ("mode", "Modo", 95),
            ("depot", "DepotID / Rama", 140),
            ("manifest", "ManifestID", 210),
            ("dl", "Descarga", 95),
        ]:
            self.queue_tree.heading(cid, text=txt)
            self.queue_tree.column(cid, width=w, anchor="w" if cid in ("name", "manifest") else "center")
        self.queue_tree.pack(fill="both", expand=True)

        # Opciones de descarga
        opts = ttk.Frame(top, style="Card.TFrame", padding=12)
        opts.pack(fill="x", pady=(0, 10))

        default_out = str(default_retrodepot_dir())
        saved_cfg = read_saved_steam_cfg(Path(default_out))

        row1 = ttk.Frame(opts, style="Card.TFrame")
        row1.pack(fill="x", pady=(0, 8))
        ttk.Label(row1, text="Inicio de sesión:", style="Card.TLabel").pack(side="left", padx=(0, 8))
        self.auth_var = tk.StringVar(value="saved")
        ttk.Radiobutton(row1, text="Cuenta guardada (QR solo 1.ª vez)", variable=self.auth_var, value="saved", command=self.update_preview).pack(side="left", padx=4)
        ttk.Radiobutton(row1, text="QR cada vez (-qr)", variable=self.auth_var, value="qr", command=self.update_preview).pack(side="left", padx=4)
        ttk.Radiobutton(row1, text="Usuario (-username)", variable=self.auth_var, value="username", command=self.update_preview).pack(side="left", padx=4)
        self.user_var = tk.StringVar(value=saved_cfg.get("STEAM_USER", ""))
        self.user_entry = ttk.Entry(row1, textvariable=self.user_var, width=20)
        self.user_entry.pack(side="left", padx=(4, 6))
        self.user_var.trace_add("write", lambda *_: self.update_preview())
        ttk.Button(row1, text="Guardar cuenta", style="Ghost.TButton", command=self.save_steam_account_cfg).pack(side="left", padx=2)
        ttk.Button(row1, text="Cerrar sesión", style="Ghost.TButton", command=self.clear_steam_account_cfg).pack(side="left", padx=(2, 8))

        self.validate_var = tk.BooleanVar(value=True)
        self.remember_var = tk.BooleanVar(value=True)
        self.combine_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row1, text="Validar", variable=self.validate_var, command=self.update_preview).pack(side="left", padx=4)
        ttk.Checkbutton(row1, text="Recordar token", variable=self.remember_var, command=self.update_preview).pack(side="left", padx=4)
        ttk.Checkbutton(row1, text="Combinar depots", variable=self.combine_var, command=self.update_preview).pack(side="left", padx=4)

        row_cfg = ttk.Frame(opts, style="Card.TFrame")
        row_cfg.pack(fill="x", pady=(0, 6))
        self.cfg_status_lbl = ttk.Label(row_cfg, text="", style="CardSub.TLabel")
        self.cfg_status_lbl.pack(side="left")

        row2 = ttk.Frame(opts, style="Card.TFrame")
        row2.pack(fill="x", pady=(0, 8))
        ttk.Label(row2, text="Carpeta de salida:", style="Card.TLabel").pack(side="left", padx=(0, 8))
        self.outdir_var = tk.StringVar(value=default_out)
        ttk.Entry(row2, textvariable=self.outdir_var, width=56).pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.outdir_var.trace_add("write", lambda *_: self.on_outdir_changed())
        ttk.Button(row2, text="Examinar...", style="Ghost.TButton", command=self.pick_outdir).pack(side="left")
        self.refresh_cfg_status()

        row3 = ttk.Frame(opts, style="Card.TFrame")
        row3.pack(fill="x")
        ttk.Label(row3, text="SO (-os):", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.dd_os_var = tk.StringVar(value="auto")
        cb_os = ttk.Combobox(row3, textvariable=self.dd_os_var, state="readonly", width=10, values=["auto", "windows", "linux", "macos"])
        cb_os.pack(side="left", padx=(0, 10))
        cb_os.bind("<<ComboboxSelected>>", lambda _e: self.update_preview())

        ttk.Label(row3, text="Arq.:", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.dd_arch_var = tk.StringVar(value="auto")
        cb_arch = ttk.Combobox(row3, textvariable=self.dd_arch_var, state="readonly", width=7, values=["auto", "64", "32"])
        cb_arch.pack(side="left", padx=(0, 10))
        cb_arch.bind("<<ComboboxSelected>>", lambda _e: self.update_preview())

        ttk.Label(row3, text="Idioma:", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.dd_lang_var = tk.StringVar(value="auto")
        cb_lang = ttk.Combobox(row3, textvariable=self.dd_lang_var, state="readonly", width=11, values=["auto", "spanish", "latam", "english", "french", "german", "italian", "portuguese", "brazilian", "japanese"])
        cb_lang.pack(side="left", padx=(0, 10))
        cb_lang.bind("<<ComboboxSelected>>", lambda _e: self.update_preview())

        ttk.Label(row3, text="Clave beta (-branchpassword):", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.dd_bpwd_var = tk.StringVar()
        ttk.Entry(row3, textvariable=self.dd_bpwd_var, width=18).pack(side="left", padx=(0, 10))
        self.dd_bpwd_var.trace_add("write", lambda *_: self.update_preview())

        ttk.Label(row3, text="Hilos:", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.dd_threads_var = tk.StringVar(value="8")
        cb_th = ttk.Combobox(row3, textvariable=self.dd_threads_var, state="readonly", width=4, values=["2", "4", "8", "12", "16"])
        cb_th.pack(side="left", padx=(0, 8))
        cb_th.bind("<<ComboboxSelected>>", lambda _e: self.update_preview())

        self.all_langs_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row3, text="Todos idiomas", variable=self.all_langs_var, command=self.update_preview).pack(side="left", padx=4)
        self.all_archs_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row3, text="Todas arq.", variable=self.all_archs_var, command=self.update_preview).pack(side="left", padx=4)

        # Vista previa de comandos
        prev = ttk.Frame(top, style="Card.TFrame", padding=10)
        prev.pack(fill="both", expand=True, pady=(0, 10))
        ttk.Label(prev, text="Vista previa (DepotDownloader y Consola de Steam)", style="CardSub.TLabel").pack(anchor="w", pady=(0, 4))
        self.preview_txt = tk.Text(prev, height=7, bg=BG_INPUT, fg=ACCENT_LIGHT, insertbackground=TEXT_MAIN, relief="flat", font=("Consolas", 9), padx=8, pady=8)
        self.preview_txt.pack(fill="both", expand=True)

        # Botonera de ejecución
        btns = ttk.Frame(top)
        btns.pack(fill="x")
        ttk.Button(btns, text="▶ Ejecutar en Terminal (DepotDownloader)", style="Accent.TButton", command=self.run_depotdownloader).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Instalar/Actualizar DepotDownloader oficial", style="Ghost.TButton", command=self.install_dd_official).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Abrir consola de Steam", style="Ghost.TButton", command=lambda: webbrowser.open("steam://open/console")).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Copiar comandos", style="Ghost.TButton", command=self.copy_preview).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Exportar script (.bat / .sh)", style="Ghost.TButton", command=self.export_script).pack(side="right")

    # ---------------- TAB 3: MI STEAM / ACF ----------------
    def _build_steam_tab(self) -> None:
        top = ttk.Frame(self.tab_steam, style="Card.TFrame", padding=10)
        top.pack(fill="x", pady=(0, 10))
        ttk.Label(top, text="Juegos detectados en tus bibliotecas de Steam (appmanifest_*.acf):", style="Card.TLabel").pack(side="left")
        ttk.Button(top, text="Actualizar lista", style="Ghost.TButton", command=self.refresh_local_steam).pack(side="right", padx=(4, 0))
        ttk.Button(top, text="Añadir carpeta steamapps...", style="Ghost.TButton", command=self.add_custom_steamapps).pack(side="right")

        cols = ("appid", "name", "build", "state", "auto", "lock", "lib")
        self.acf_tree = ttk.Treeview(self.tab_steam, columns=cols, show="headings")
        for cid, txt, w in [
            ("appid", "AppID", 85),
            ("name", "Juego", 250),
            ("build", "BuildID", 95),
            ("state", "StateFlags", 80),
            ("auto", "AutoUpdate", 90),
            ("lock", "Solo lectura", 110),
            ("lib", "Biblioteca", 300),
        ]:
            self.acf_tree.heading(cid, text=txt)
            self.acf_tree.column(cid, width=w, anchor="w" if cid in ("name", "lib") else "center")
        self.acf_tree.pack(fill="both", expand=True, pady=(0, 10))

        act = ttk.Frame(self.tab_steam)
        act.pack(fill="x")
        ttk.Button(act, text="Bloquear .acf (solo lectura)", style="Accent.TButton", command=lambda: self.toggle_acf(True)).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="Desbloquear .acf", style="Ghost.TButton", command=lambda: self.toggle_acf(False)).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="Parchear StateFlags=4 / AutoUpdate=1", style="Ghost.TButton", command=self.patch_selected_acf).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="Inspeccionar depots", style="Ghost.TButton", command=self.load_from_acf).pack(side="left", padx=(0, 6))
        ttk.Button(act, text="Copia de seguridad carpeta", style="Ghost.TButton", command=self.backup_acf_game).pack(side="right")

    # ---------------- TAB 4: GUÍA Y LEGAL ----------------
    def _build_help_tab(self) -> None:
        box = tk.Text(self.tab_help, bg=BG_CARD, fg=TEXT_MAIN, relief="flat", wrap="word", font=("Segoe UI", 10), padx=18, pady=16)
        box.pack(fill="both", expand=True)
        guide = (
            "AVISO LEGAL Y FUNCIONAMIENTO\n"
            "• RetroDepot es una interfaz para descargar versiones anteriores de juegos QUE YA POSEES en Steam.\n"
            "• Utiliza exclusivamente SteamRE/DepotDownloader y la consola oficial de Steam (download_depot).\n"
            "• Valve verifica la licencia de tu cuenta en sus servidores. No descarga juegos pirateados ni salta el DRM.\n"
            "• Tu contraseña nunca se guarda en disco ni se envía a terceros (recomendamos iniciar sesión con -qr).\n\n"
            "CÓMO DESCARGAR UNA VERSIÓN QUE NO APARECE EN STEAM\n"
            "1. Busca el juego por nombre o escribe su AppID (incluso si fue retirado de la tienda, si lo tienes en tu biblioteca).\n"
            "2. Comprueba primero el desplegable 'Rama / Versión': muchos juegos mantienen versiones antiguas oficiales.\n"
            "3. Si solo existe la rama 'public', selecciona el depot de tu sistema y pulsa 'Historial en SteamDB'.\n"
            "4. En SteamDB, copia el ManifestID (número largo de ~19 dígitos) correspondiente a la fecha deseada.\n"
            "5. Haz doble clic en la fila del depot en RetroDepot, pega el ManifestID y añádelo a la cola.\n"
            "6. En la pestaña 'Cola y Descarga', pulsa 'Ejecutar en Terminal' y escanea el código QR con Steam móvil.\n"
            "7. Cierra Steam, haz copia de seguridad de tu carpeta actual, copia los archivos descargados y bloquea\n"
            "   el archivo appmanifest_<AppID>.acf desde la pestaña 'Mi Steam / Bloqueo ACF'.\n\n"
            "NOTA SOBRE RESTRICCIONES DE VALVE\n"
            "Desde 2021 Steam usa 'manifest request codes' (por eso DepotDownloader funciona mucho mejor que download_depot).\n"
            "Desde 2025 algunos editores restringen ciertos manifests muy antiguos ('no manifest request code' / Access Denied).\n"
            "En esos casos, consulta PCGamingWiki o GOG (instaladores offline con rollback oficial).\n"
        )
        box.insert("1.0", guide)
        box.configure(state="disabled")

        links = ttk.Frame(self.tab_help)
        links.pack(fill="x", pady=(8, 0))
        ttk.Button(links, text="GitHub SteamRE/DepotDownloader ↗", style="Ghost.TButton", command=lambda: webbrowser.open("https://github.com/SteamRE/DepotDownloader/releases")).pack(side="left", padx=4)
        ttk.Button(links, text="SteamDB ↗", style="Ghost.TButton", command=lambda: webbrowser.open("https://steamdb.info/")).pack(side="left", padx=4)
        ttk.Button(links, text="PCGamingWiki ↗", style="Ghost.TButton", command=lambda: webbrowser.open("https://www.pcgamingwiki.com/")).pack(side="left", padx=4)
        ttk.Button(links, text="GOG.com ↗", style="Ghost.TButton", command=lambda: webbrowser.open("https://www.gog.com/")).pack(side="left", padx=4)

    # ---------------- LÓGICA ----------------
    def set_status(self, msg: str) -> None:
        self.after(0, lambda: self.status_var.set(msg))

    def refresh_dd_status(self) -> None:
        dd = find_depotdownloader()
        if dd:
            self.dd_badge.configure(text=f"● DepotDownloader listo", foreground=GREEN)
        else:
            self.dd_badge.configure(text="○ DepotDownloader no instalado", foreground=AMBER)

    def on_search(self) -> None:
        q = self.search_var.get().strip()
        if not q:
            return
        # URL de Steam / SteamDB o AppID numérico
        m = re.search(r"/(?:app)/(\d+)", q)
        if m:
            self.load_app(m.group(1))
            return
        if q.isdigit():
            self.load_app(q)
            return

        self.set_status(f"Buscando '{q}' en la tienda de Steam...")

        def worker() -> None:
            try:
                url = f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote(q)}&l=spanish&cc=ES"
                data = http_get_json(url)
                items = data.get("items") or []
                self.after(0, lambda: self._show_search_picker(q, items))
            except Exception as exc:
                self.set_status(f"Error de búsqueda: {exc}")
                self.after(0, lambda: messagebox.showerror("Error de red", f"No se pudo buscar en Steam:\n{exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def _show_search_picker(self, query: str, items: list[dict]) -> None:
        if not items:
            self.set_status(f"Sin resultados para '{query}'. Si el juego fue retirado de Steam, introduce su AppID numérico.")
            messagebox.showinfo("Sin resultados", f"No se encontraron juegos para '{query}'.\n\nSi el juego fue retirado de la tienda, busca su AppID en SteamDB y escríbelo directamente.")
            return
        if len(items) == 1:
            self.load_app(str(items[0]["id"]))
            return

        win = tk.Toplevel(self)
        win.title(f"Resultados para '{query}'")
        win.geometry("540x360")
        win.configure(bg=BG_PANEL)
        lb = tk.Listbox(win, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground=ACCENT, selectforeground="#05131f", font=("Segoe UI", 10), relief="flat", padx=8, pady=6)
        lb.pack(fill="both", expand=True, padx=12, pady=12)
        for it in items[:20]:
            lb.insert("end", f"[{it['id']}]  {it['name']}")

        def pick(_e=None) -> None:
            sel = lb.curselection()
            if not sel:
                return
            aid = str(items[sel[0]]["id"])
            win.destroy()
            self.load_app(aid)

        lb.bind("<Double-1>", pick)
        ttk.Button(win, text="Cargar juego seleccionado", style="Accent.TButton", command=pick).pack(pady=(0, 12))

    def load_app(self, app_id: str) -> None:
        app_id = app_id.strip()
        if not app_id.isdigit():
            return
        self.search_var.set(app_id)
        self.set_status(f"Cargando metadatos y depots de AppID {app_id}...")

        def worker() -> None:
            try:
                raw = http_get_json(f"https://api.steamcmd.net/v1/info/{app_id}", timeout=14)
                info = (raw.get("data") or {}).get(app_id)
                if not info or not isinstance(info, dict):
                    raise ValueError(f"No se encontraron datos públicos para el AppID {app_id}.")
                common = info.get("common") or {}
                config = info.get("config") or {}
                depots_dict = info.get("depots") or {}
                branches_dict = depots_dict.get("branches") or {}

                branches = []
                for bname, bval in branches_dict.items():
                    if not isinstance(bval, dict):
                        continue
                    branches.append(
                        {
                            "name": bname,
                            "buildid": str(bval.get("buildid") or "—"),
                            "timeupdated": fmt_ts(bval.get("timeupdated") or bval.get("timebuildupdated")),
                            "desc": str(bval.get("description") or ""),
                            "pwd": bool(bval.get("pwdrequired")),
                        }
                    )
                branches.sort(key=lambda b: (0 if b["name"] == "public" else 1, b["name"].lower()))

                depots = []
                for dk, dv in depots_dict.items():
                    if not dk.isdigit() or not isinstance(dv, dict):
                        continue
                    cfg = dv.get("config") or {}
                    is_shared = str(dv.get("sharedinstall") or "") == "1" or str(dv.get("depotfromapp") or "") == "228980"
                    manifests_out = {}
                    for mbranch, mval in (dv.get("manifests") or {}).items():
                        if isinstance(mval, dict):
                            manifests_out[mbranch] = {
                                "gid": str(mval.get("gid") or ""),
                                "download": int(mval.get("download") or 0),
                                "size": int(mval.get("size") or 0),
                            }
                        elif isinstance(mval, (str, int)):
                            manifests_out[mbranch] = {"gid": str(mval), "download": 0, "size": 0}

                    depots.append(
                        {
                            "depot_id": dk,
                            "os": str(cfg.get("oslist") or "").lower(),
                            "arch": str(cfg.get("osarch") or ""),
                            "language": str(cfg.get("language") or "").lower(),
                            "dlc": str(dv.get("dlcappid") or ""),
                            "is_shared": is_shared,
                            "manifests": manifests_out,
                        }
                    )
                depots.sort(key=lambda d: (1 if d["is_shared"] else 0, 1 if d["dlc"] else 0, 1 if d["language"] else 0, int(d["depot_id"])))

                # Mezclar catálogo local de versiones históricas verificadas (manifests_catalog.json)
                here = Path(__file__).resolve().parent
                for cpath in (here / "manifests_catalog.json", here.parent / "manifests_catalog.json"):
                    if cpath.is_file():
                        try:
                            cat = json.loads(cpath.read_text(encoding="utf-8"))
                            existing_bnames = {str(b.get("name") or "").lower() for b in branches}
                            for entry in cat.get(app_id) or []:
                                ver = str(entry.get("version") or "").strip()
                                dep_map = entry.get("depots") or {}
                                if not ver or not dep_map:
                                    continue
                                if ver.lower() in existing_bnames:
                                    continue
                                existing_bnames.add(ver.lower())
                                branches.append(
                                    {
                                        "name": ver,
                                        "buildid": "SteamDB",
                                        "timeupdated": str(entry.get("date") or "—"),
                                        "desc": f"[Histórica] {entry.get('label') or ''}".strip(),
                                        "pwd": False,
                                        "historical": True,
                                    }
                                )
                                for d in depots:
                                    if d["depot_id"] in dep_map:
                                        d["manifests"][ver] = {"gid": str(dep_map[d["depot_id"]]), "download": 0, "size": 0}
                        except Exception:
                            pass
                        break

                beta_codes: list[dict] = []
                for bpath in (here / "beta_codes_catalog.json", here.parent / "beta_codes_catalog.json"):
                    if bpath.is_file():
                        try:
                            braw = json.loads(bpath.read_text(encoding="utf-8"))
                            beta_codes = [c for c in (braw.get("official_beta_codes") or []) if str(c.get("app_id")) == str(app_id)]
                        except Exception:
                            pass
                        break

                parsed = {
                    "app_id": app_id,
                    "name": common.get("name") or f"App {app_id}",
                    "installdir": config.get("installdir") or common.get("name") or f"app_{app_id}",
                    "branches": branches,
                    "depots": depots,
                    "beta_codes": beta_codes,
                }
                self.after(0, lambda: self._apply_loaded_app(parsed))
            except Exception as exc:
                self.set_status(f"Error al cargar App {app_id}: {exc}")
                self.after(0, lambda: messagebox.showerror("Error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _load_local_json(self, filename: str) -> dict:
        here = Path(__file__).resolve().parent
        cands = [here / filename, here.parent / filename]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cands.insert(0, Path(meipass) / filename)
        for p in cands:
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        return data
                except Exception:
                    pass
        return {}

    def _load_steam_index(self) -> list[tuple[str, str]]:
        if hasattr(self, "_cached_steam_index") and self._cached_steam_index is not None:
            return self._cached_steam_index
        import gzip

        here = Path(__file__).resolve().parent
        rows: list[tuple[str, str]] = []
        cands = [here / "steam_games_index.tsv.gz", here.parent / "steam_games_index.tsv.gz"]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cands.insert(0, Path(meipass) / "steam_games_index.tsv.gz")
        for p in cands:
            if p.is_file():
                try:
                    raw = gzip.decompress(p.read_bytes()).decode("utf-8", errors="replace")
                    for line in raw.splitlines():
                        tab = line.find("\t")
                        if tab > 0:
                            rows.append((line[:tab], line[tab + 1 :]))
                except Exception:
                    pass
                break
        self._cached_steam_index = rows
        return rows

    def open_catalog_dialog(self) -> None:
        cat = self._load_local_json("manifests_catalog.json")
        bdata = self._load_local_json("beta_codes_catalog.json")
        meta = bdata.get("games_meta") or {}
        idx_rows = self._load_steam_index()
        win = tk.Toplevel(self)
        win.title(f"Catálogo · {len(cat):,} con versiones / {len(idx_rows):,} juegos Steam")
        win.geometry("680x490")
        win.configure(bg=BG_ROOT)

        top = ttk.Frame(win, style="Card.TFrame", padding=10)
        top.pack(fill="x", padx=10, pady=(10, 6))
        ttk.Label(top, text="Filtrar:", style="Card.TLabel").pack(side="left", padx=(0, 6))
        qvar = tk.StringVar()
        ent = ttk.Entry(top, textvariable=qvar, width=32)
        ent.pack(side="left", fill="x", expand=True)
        all_var = tk.BooleanVar(value=False)
        if idx_rows:
            ttk.Checkbutton(top, text=f"Todos ({len(idx_rows):,})", variable=all_var).pack(side="left", padx=(8, 0))

        info_lbl = ttk.Label(win, text="", style="CardSub.TLabel", padding=(12, 2))
        info_lbl.pack(fill="x")

        lb = tk.Listbox(win, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground=ACCENT, font=("Consolas", 10), activestyle="none")
        lb.pack(fill="both", expand=True, padx=10, pady=4)
        rows = sorted(
            [(aid, (meta.get(aid) or {}).get("name") or f"App {aid}", len(vers), ", ".join(v.get("version", "") for v in vers[:3])) for aid, vers in cat.items()],
            key=lambda r: (0 if r[0] == "105600" else 1, -r[2], r[1].lower()),
        )
        shown: list[str] = []

        def refresh(*_a) -> None:
            lb.delete(0, "end")
            shown.clear()
            q = qvar.get().strip().lower()
            cap = 300
            if not all_var.get():
                total_m = 0
                for aid, name, cnt, prev in rows:
                    if q and q not in name.lower() and q not in aid and q not in prev.lower():
                        continue
                    total_m += 1
                    if len(shown) < cap:
                        shown.append(aid)
                        lb.insert("end", f"{name} ({aid}) — {cnt} ver. [{prev}]")
                info_lbl.configure(text=f"Mostrando {len(shown)} de {total_m:,} juegos con versiones precargadas.")
            else:
                total_m = 0
                for aid, name in idx_rows:
                    if q and q not in name.lower() and q not in aid:
                        continue
                    total_m += 1
                    if len(shown) < cap:
                        shown.append(aid)
                        vc = len(cat.get(aid) or ())
                        tag = f" — {vc} ver. listas" if vc else " — en vivo"
                        lb.insert("end", f"{name} ({aid}){tag}")
                info_lbl.configure(text=f"Mostrando {len(shown)} de {total_m:,} juegos del índice completo ({len(idx_rows):,}). Escribe para filtrar.")

        def choose(*_a) -> None:
            sel = lb.curselection()
            if not sel:
                return
            aid = shown[sel[0]]
            win.destroy()
            self.load_app(aid)

        qvar.trace_add("write", refresh)
        all_var.trace_add("write", refresh)
        lb.bind("<Double-Button-1>", choose)
        refresh()
        ent.focus_set()

        foot = ttk.Frame(win, style="Card.TFrame", padding=8)
        foot.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Button(foot, text="Abrir juego seleccionado", style="Accent.TButton", command=choose).pack(side="right")
        ttk.Button(foot, text="Cerrar", style="Ghost.TButton", command=win.destroy).pack(side="right", padx=6)

    def open_beta_codes_dialog(self) -> None:
        bdata = self._load_local_json("beta_codes_catalog.json")
        codes = bdata.get("official_beta_codes") or []
        win = tk.Toplevel(self)
        win.title("Códigos oficiales de betas privadas")
        win.geometry("700x430")
        win.configure(bg=BG_ROOT)

        note = ttk.Label(
            win,
            text="Solo códigos públicos oficiales publicados por desarrolladores. RetroDepot NO genera ni descifra contraseñas secretas de Steam (las valida Valve en servidor).",
            style="CardSub.TLabel",
            wraplength=660,
            padding=10,
        )
        note.pack(fill="x", padx=10, pady=(8, 4))

        lb = tk.Listbox(win, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground=ACCENT, font=("Consolas", 10), activestyle="none")
        lb.pack(fill="both", expand=True, padx=10, pady=4)
        for c in codes:
            st = (c.get("status") or "active").upper()
            code_txt = c.get("code") or "Portal Paradox"
            lb.insert("end", f"[{st}] {c.get('game')} ({c.get('app_id')}) · rama: {c.get('branch')} · código: {code_txt}")

        def use_selected() -> None:
            sel = lb.curselection()
            if not sel:
                return
            c = codes[sel[0]]
            if c.get("status") != "active" or not c.get("code"):
                url = c.get("source_url")
                if url:
                    webbrowser.open(url)
                messagebox.showinfo("Aviso", c.get("description") or c.get("notes") or "Este código requiere el portal oficial o fue retirado.")
                return
            self.dd_bpwd_var.set(str(c["code"]))
            self.queue.append(
                {
                    "app_id": str(c["app_id"]),
                    "app_name": str(c.get("game") or f"App {c['app_id']}"),
                    "installdir": str(c.get("game") or f"app_{c['app_id']}"),
                    "depot_id": "",
                    "manifest_id": "",
                    "branch": str(c["branch"]),
                    "branch_password": str(c["code"]),
                    "label": f"Beta oficial '{c['branch']}'",
                    "mode": "branch",
                    "os": "",
                }
            )
            self.render_queue()
            self.update_preview()
            self.clipboard_clear()
            self.clipboard_append(str(c["code"]))
            win.destroy()
            self.set_status(f"Rama '{c['branch']}' añadida con -branchpassword (código copiado al portapapeles).")

        foot = ttk.Frame(win, style="Card.TFrame", padding=8)
        foot.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Button(foot, text="Usar en Cola (-branchpassword) y copiar", style="Accent.TButton", command=use_selected).pack(side="right")
        ttk.Button(foot, text="Cerrar", style="Ghost.TButton", command=win.destroy).pack(side="right", padx=6)

    def _apply_loaded_app(self, app: dict) -> None:
        self.current_app = app
        self.depots_raw = app["depots"]
        self.custom_manifests.clear()
        self.app_title_lbl.configure(text=f"{app['name']}  (AppID: {app['app_id']})")
        active_codes = [c for c in (app.get("beta_codes") or []) if c.get("status") == "active" and c.get("code")]
        code_hint = f"  ·  Código beta oficial: {active_codes[0]['code']} ({active_codes[0]['branch']})" if active_codes else ""
        self.app_meta_lbl.configure(text=f"Carpeta: {app['installdir']}  ·  {len(app['branches'])} ramas  ·  {len(app['depots'])} depots{code_hint}")
        self.btn_steamdb.configure(state="normal")
        self.btn_pcgw.configure(state="normal")

        labels = []
        for b in app["branches"]:
            extra = f" — {b['desc']}" if b["desc"] else ""
            lock = " [clave]" if b["pwd"] else ""
            labels.append(f"{b['name']}  (build {b['buildid']} · {b['timeupdated']}){lock}{extra}")
        self.branch_combo["values"] = labels or ["public"]
        self.branch_combo.current(0)
        self.current_branch = app["branches"][0]["name"] if app["branches"] else "public"
        self.render_depots()
        self.set_status(f"Cargado {app['name']} ({app['app_id']}). Selecciona los depots o cambia de rama.")

    def on_branch_changed(self) -> None:
        if not self.current_app:
            return
        idx = self.branch_combo.current()
        if 0 <= idx < len(self.current_app["branches"]):
            self.current_branch = self.current_app["branches"][idx]["name"]
            self.render_depots()

    def render_depots(self) -> None:
        self.depot_tree.delete(*self.depot_tree.get_children())
        osf = self.os_filter_var.get()
        show_shared = self.show_shared_var.get()
        br = self.current_branch

        for d in self.depots_raw:
            if d["is_shared"] and not show_shared:
                continue
            dos = d["os"]
            if osf == "windows" and dos and "windows" not in dos:
                continue
            if osf == "linux" and dos and "linux" not in dos:
                continue
            if osf == "macos" and dos and "macos" not in dos:
                continue
            if osf == "común" and dos:
                continue

            minfo = d["manifests"].get(br) or d["manifests"].get("public") or {}
            gid = self.custom_manifests.get(d["depot_id"], minfo.get("gid", ""))
            os_lbl = (dos.upper() if dos else "Común") + (f" {d['arch']}b" if d["arch"] else "")
            lang_lbl = LANG_ES.get(d["language"], d["language"].title()) if d["language"] else "Base / Todos"
            if d["is_shared"]:
                role = "Redistribuible"
            elif d["dlc"]:
                role = f"DLC #{d['dlc']}"
            elif d["language"]:
                role = "Paquete de idioma"
            else:
                role = "Contenido principal"
            self.depot_tree.insert(
                "",
                "end",
                iid=d["depot_id"],
                values=(d["depot_id"], os_lbl, lang_lbl, role, fmt_bytes(minfo.get("download")), fmt_bytes(minfo.get("size")), gid or "(pegar de SteamDB)"),
            )

    def edit_selected_manifest(self) -> None:
        sel = self.depot_tree.selection()
        if not sel:
            return
        depot_id = sel[0]
        cur_vals = self.depot_tree.item(depot_id, "values")
        cur_gid = "" if "(" in str(cur_vals[6]) else str(cur_vals[6])

        win = tk.Toplevel(self)
        win.title(f"Editar ManifestID — Depot {depot_id}")
        win.geometry("460x190")
        win.configure(bg=BG_PANEL)
        ttk.Label(win, text=f"Pega el ManifestID histórico de SteamDB para el Depot {depot_id}:", background=BG_PANEL, foreground=TEXT_MAIN).pack(anchor="w", padx=14, pady=(14, 6))
        var = tk.StringVar(value=cur_gid)
        ent = ttk.Entry(win, textvariable=var, width=48)
        ent.pack(fill="x", padx=14, pady=(0, 10))
        ent.focus_set()

        btns = ttk.Frame(win, style="Panel.TFrame")
        btns.pack(fill="x", padx=14, pady=6)
        ttk.Button(btns, text="Abrir historial en SteamDB ↗", style="Ghost.TButton", command=lambda: webbrowser.open(f"https://steamdb.info/depot/{depot_id}/manifests/")).pack(side="left")

        def save(_e=None) -> None:
            raw = var.get().strip()
            m = re.search(r"\b(\d{10,22})\b", raw)
            if raw and not m:
                messagebox.showwarning("Formato inválido", "El ManifestID debe ser un número (por ejemplo de 16 a 20 dígitos).")
                return
            self.custom_manifests[depot_id] = m.group(1) if m else ""
            win.destroy()
            self.render_depots()

        ent.bind("<Return>", save)
        ttk.Button(btns, text="Guardar", style="Accent.TButton", command=save).pack(side="right")

    def on_paste_steamdb(self) -> None:
        try:
            clip = self.clipboard_get().strip()
        except tk.TclError:
            clip = ""
        m = re.search(r"download_depot\s+(\d+)\s+(\d+)(?:\s+(\d+))?", clip, re.IGNORECASE)
        if m:
            aid, did, mid = m.group(1), m.group(2), m.group(3) or ""
            self.queue.append(
                {
                    "app_id": aid,
                    "app_name": f"App {aid}",
                    "installdir": f"app_{aid}",
                    "mode": "manifest",
                    "depot_id": did,
                    "manifest_id": mid,
                    "branch": "manual",
                    "download": 0,
                }
            )
            self.render_queue()
            self.nb.select(self.tab_queue)
            self.set_status(f"Importado desde portapapeles: App {aid} / Depot {did} / Manifest {mid or 'actual'}")
            return
        messagebox.showinfo("Pegar desde SteamDB", "Copia primero un comando como:\ndownload_depot 489830 489831 3660787314279169352\ny vuelve a pulsar este botón.")

    def open_app_steamdb(self) -> None:
        if self.current_app:
            webbrowser.open(f"https://steamdb.info/app/{self.current_app['app_id']}/depots/")

    def open_app_patchnotes(self) -> None:
        if self.current_app:
            webbrowser.open(f"https://steamdb.info/app/{self.current_app['app_id']}/patchnotes/")

    def open_batch_import_dialog(self) -> None:
        win = tk.Toplevel(self)
        win.title("Importar lote de comandos SteamDB")
        win.geometry("620x360")
        win.configure(bg=BG_PANEL)
        ttk.Label(
            win,
            text="Pega varias líneas (download_depot <app> <depot> <manifest>, DepotDownloader -app ... o 'app depot manifest'):",
            background=BG_PANEL,
            foreground=TEXT_MAIN,
            wraplength=580,
        ).pack(anchor="w", padx=14, pady=(12, 6))
        txt = tk.Text(win, bg=BG_INPUT, fg=ACCENT_LIGHT, insertbackground=TEXT_MAIN, relief="flat", font=("Consolas", 9), padx=8, pady=8)
        txt.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        try:
            clip = self.clipboard_get().strip()
            if "download_depot" in clip.lower() or "-depot" in clip.lower():
                txt.insert("1.0", clip)
        except tk.TclError:
            pass
        txt.focus_set()

        def do_import() -> None:
            raw = txt.get("1.0", "end").strip()
            added = 0
            cur_aid = self.current_app["app_id"] if self.current_app else ""
            cur_name = self.current_app["name"] if self.current_app else ""
            cur_dir = self.current_app["installdir"] if self.current_app else ""

            for m in re.finditer(r"download_depot\s+(\d+)\s+(\d+)(?:\s+(\d+))?", raw, re.IGNORECASE):
                aid, did, mid = m.group(1), m.group(2), m.group(3) or ""
                self.queue.append(
                    {
                        "app_id": aid,
                        "app_name": cur_name if aid == cur_aid else f"App {aid}",
                        "installdir": cur_dir if aid == cur_aid else f"app_{aid}",
                        "mode": "manifest",
                        "depot_id": did,
                        "manifest_id": mid,
                        "branch": "manual",
                        "branch_password": "",
                        "download": 0,
                    }
                )
                added += 1

            if added == 0 and "-app" in raw.lower():
                for line in raw.splitlines():
                    ma = re.search(r"-app\s+(\d+)", line, re.IGNORECASE)
                    md = re.search(r"-depot\s+([\d\s]+?)(?:\s+-|$)", line, re.IGNORECASE)
                    mm = re.search(r"-manifest\s+([\d\s]+?)(?:\s+-|$)", line, re.IGNORECASE)
                    if ma and md:
                        aid = ma.group(1)
                        dlist = re.findall(r"\d+", md.group(1))
                        mlist = re.findall(r"\d+", mm.group(1)) if mm else []
                        for i, did in enumerate(dlist):
                            self.queue.append(
                                {
                                    "app_id": aid,
                                    "app_name": cur_name if aid == cur_aid else f"App {aid}",
                                    "installdir": cur_dir if aid == cur_aid else f"app_{aid}",
                                    "mode": "manifest",
                                    "depot_id": did,
                                    "manifest_id": mlist[i] if i < len(mlist) else "",
                                    "branch": "manual",
                                    "branch_password": "",
                                    "download": 0,
                                }
                            )
                            added += 1

            if added == 0:
                for line in raw.splitlines():
                    nums = re.findall(r"\b\d+\b", line)
                    if len(nums) == 3 and len(nums[2]) >= 10:
                        aid, did, mid = nums
                        self.queue.append(
                            {
                                "app_id": aid,
                                "app_name": cur_name if aid == cur_aid else f"App {aid}",
                                "installdir": cur_dir if aid == cur_aid else f"app_{aid}",
                                "mode": "manifest",
                                "depot_id": did,
                                "manifest_id": mid,
                                "branch": "manual",
                                "branch_password": "",
                                "download": 0,
                            }
                        )
                        added += 1

            if added == 0:
                messagebox.showwarning("Sin coincidencias", "No se detectó ningún comando válido.\nEjemplo:\ndownload_depot 489830 489831 3660787314279169352")
                return
            win.destroy()
            self.render_queue()
            self.nb.select(self.tab_queue)
            self.set_status(f"Importados {added} elemento(s) a la cola.")

        bf = ttk.Frame(win, style="Panel.TFrame")
        bf.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(bf, text="Cancelar", style="Ghost.TButton", command=win.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bf, text="Detectar y añadir todo", style="Accent.TButton", command=do_import).pack(side="right")

    def open_manual_entry_dialog(self) -> None:
        win = tk.Toplevel(self)
        win.title("Añadir entrada manual (cualquier AppID / versión)")
        win.geometry("470x340")
        win.configure(bg=BG_PANEL)

        f = ttk.Frame(win, style="Panel.TFrame", padding=14)
        f.pack(fill="both", expand=True)
        mode_var = tk.StringVar(value="manifest")
        aid_var = tk.StringVar(value=self.current_app["app_id"] if self.current_app else "")
        name_var = tk.StringVar(value=self.current_app["name"] if self.current_app else "")
        did_var = tk.StringVar()
        mid_var = tk.StringVar()
        br_var = tk.StringVar()
        bp_var = tk.StringVar()

        r_row = ttk.Frame(f, style="Panel.TFrame")
        r_row.pack(fill="x", pady=(0, 8))
        ttk.Radiobutton(r_row, text="Depot + ManifestID", variable=mode_var, value="manifest").pack(side="left", padx=(0, 12))
        ttk.Radiobutton(r_row, text="Rama / beta privada", variable=mode_var, value="branch").pack(side="left")

        for lbl, var in [
            ("AppID *:", aid_var),
            ("Nombre del juego:", name_var),
            ("DepotID (modo Depot):", did_var),
            ("ManifestID histórico (opcional):", mid_var),
            ("Nombre de rama (modo Rama):", br_var),
            ("Clave beta -branchpassword (opcional):", bp_var),
        ]:
            row = ttk.Frame(f, style="Panel.TFrame")
            row.pack(fill="x", pady=4)
            ttk.Label(row, text=lbl, background=BG_PANEL, foreground=TEXT_SUB, width=30).pack(side="left")
            ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)

        def save() -> None:
            aid = re.sub(r"\D", "", aid_var.get())
            if not aid:
                messagebox.showwarning("Falta AppID", "El AppID numérico es obligatorio.")
                return
            nm = name_var.get().strip() or f"App {aid}"
            if mode_var.get() == "branch":
                br = br_var.get().strip()
                if not br:
                    messagebox.showwarning("Falta rama", "Indica el nombre de la rama.")
                    return
                self.queue.append(
                    {
                        "app_id": aid,
                        "app_name": nm,
                        "installdir": nm,
                        "mode": "branch",
                        "depot_id": "",
                        "manifest_id": "",
                        "branch": br,
                        "branch_password": bp_var.get().strip(),
                        "download": 0,
                    }
                )
            else:
                did = re.sub(r"\D", "", did_var.get())
                mid = re.sub(r"\D", "", mid_var.get())
                if not did:
                    messagebox.showwarning("Falta DepotID", "El DepotID numérico es obligatorio.")
                    return
                self.queue.append(
                    {
                        "app_id": aid,
                        "app_name": nm,
                        "installdir": nm,
                        "mode": "manifest",
                        "depot_id": did,
                        "manifest_id": mid,
                        "branch": "manual",
                        "branch_password": "",
                        "download": 0,
                    }
                )
            win.destroy()
            self.render_queue()
            self.nb.select(self.tab_queue)

        bf = ttk.Frame(f, style="Panel.TFrame")
        bf.pack(fill="x", pady=(12, 0))
        ttk.Button(bf, text="Cancelar", style="Ghost.TButton", command=win.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bf, text="Añadir a la cola", style="Accent.TButton", command=save).pack(side="right")

    def open_app_pcgw(self) -> None:
        if self.current_app:
            q = urllib.parse.quote(self.current_app["name"])
            webbrowser.open(f"https://www.pcgamingwiki.com/wiki/Special:Search?search={q}")

    def open_depot_steamdb(self) -> None:
        sel = self.depot_tree.selection()
        if not sel:
            messagebox.showinfo("Selecciona un depot", "Haz clic primero en un depot de la tabla.")
            return
        webbrowser.open(f"https://steamdb.info/depot/{sel[0]}/manifests/")

    def add_selected_depots(self) -> None:
        if not self.current_app:
            return
        sel = self.depot_tree.selection()
        if not sel:
            messagebox.showinfo("Sin selección", "Selecciona uno o varios depots de la tabla.")
            return
        added = 0
        for did in sel:
            d = next((x for x in self.depots_raw if x["depot_id"] == did), None)
            if not d:
                continue
            minfo = d["manifests"].get(self.current_branch) or d["manifests"].get("public") or {}
            gid = self.custom_manifests.get(did, minfo.get("gid", ""))
            self.queue.append(
                {
                    "app_id": self.current_app["app_id"],
                    "app_name": self.current_app["name"],
                    "installdir": self.current_app["installdir"],
                    "mode": "manifest",
                    "depot_id": did,
                    "manifest_id": gid,
                    "branch": self.current_branch,
                    "download": minfo.get("download", 0),
                }
            )
            added += 1
        self.render_queue()
        self.set_status(f"Añadidos {added} depot(s) a la cola.")

    def add_branch_to_queue(self) -> None:
        if not self.current_app:
            return
        binfo = next((b for b in self.current_app["branches"] if b["name"] == self.current_branch), None)
        if binfo and binfo.get("historical"):
            added = 0
            for d in self.depots_raw:
                minfo = d["manifests"].get(self.current_branch)
                if minfo and minfo.get("gid"):
                    self.queue.append(
                        {
                            "app_id": self.current_app["app_id"],
                            "app_name": self.current_app["name"],
                            "installdir": self.current_app["installdir"],
                            "mode": "manifest",
                            "depot_id": d["depot_id"],
                            "manifest_id": minfo["gid"],
                            "branch": self.current_branch,
                            "branch_password": "",
                            "download": 0,
                        }
                    )
                    added += 1
            self.render_queue()
            self.set_status(f"Añadida versión histórica '{self.current_branch}' ({added} depot/manifest) a la cola.")
            return
        self.queue.append(
            {
                "app_id": self.current_app["app_id"],
                "app_name": self.current_app["name"],
                "installdir": self.current_app["installdir"],
                "mode": "branch",
                "depot_id": "",
                "manifest_id": "",
                "branch": self.current_branch,
                "download": 0,
            }
        )
        self.render_queue()
        self.set_status(f"Añadida rama '{self.current_branch}' completa a la cola.")

    def render_queue(self) -> None:
        self.queue_tree.delete(*self.queue_tree.get_children())
        for i, it in enumerate(self.queue):
            self.queue_tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    it["app_id"],
                    it["app_name"],
                    "Rama" if it["mode"] == "branch" else "Manifest",
                    it["branch"] if it["mode"] == "branch" else it["depot_id"],
                    "—" if it["mode"] == "branch" else (it["manifest_id"] or "(último)"),
                    fmt_bytes(it.get("download")),
                ),
            )
        self.nb.tab(self.tab_queue, text=f"2. Cola y Descarga ({len(self.queue)})")
        self.update_preview()

    def remove_selected_queue(self) -> None:
        sels = sorted((int(x) for x in self.queue_tree.selection()), reverse=True)
        for i in sels:
            if 0 <= i < len(self.queue):
                self.queue.pop(i)
        self.render_queue()

    def clear_queue(self) -> None:
        self.queue.clear()
        self.render_queue()

    def pick_outdir(self) -> None:
        d = filedialog.askdirectory(initialdir=self.outdir_var.get() or str(Path.home()))
        if d:
            self.outdir_var.set(d)

    def _current_out_dir(self) -> Path:
        raw = self.outdir_var.get().strip() if hasattr(self, "outdir_var") else ""
        return Path(raw) if raw else default_retrodepot_dir()

    def refresh_cfg_status(self) -> None:
        if not hasattr(self, "cfg_status_lbl"):
            return
        cfg = read_saved_steam_cfg(self._current_out_dir())
        u = cfg.get("STEAM_USER", "")
        saved = cfg.get("SESSION_SAVED") == "1"
        p = cfg.get("CFG_PATH", "")
        if u and saved:
            self.cfg_status_lbl.configure(text=f"✓ Archivo activo: {p}  ·  Usuario: {u} (sesión vinculada, sin QR · sin contraseña)")
        elif u:
            self.cfg_status_lbl.configure(text=f"• Archivo listo: {p}  ·  Usuario: {u} (1.ª descarga vinculará el token oficial via QR)")
        else:
            self.cfg_status_lbl.configure(text=f"ℹ Archivo automático: {p}  (escribe tu usuario Steam y pulsa «Guardar cuenta» — nunca guarda contraseña)")

    def on_outdir_changed(self) -> None:
        cfg = read_saved_steam_cfg(self._current_out_dir())
        if cfg.get("STEAM_USER") and not self.user_var.get().strip():
            self.user_var.set(cfg["STEAM_USER"])
        self.refresh_cfg_status()
        self.update_preview()

    def save_steam_account_cfg(self) -> None:
        u = sanitize_steam_user(self.user_var.get())
        if not u:
            messagebox.showwarning("Usuario requerido", "Escribe tu nombre de inicio de sesión de Steam (en minúsculas, sin correo ni apodo).\n\nNunca se guarda tu contraseña.")
            return
        self.user_var.set(u)
        out_dir = self._current_out_dir()
        prev = read_saved_steam_cfg(out_dir)
        keep_saved = (prev.get("STEAM_USER") == u and prev.get("SESSION_SAVED") == "1")
        dd = find_depotdownloader(out_dir)
        cfg_path = write_saved_steam_cfg(out_dir, u, session_saved=keep_saved, dd_bin=str(dd) if dd else "")
        self.refresh_cfg_status()
        self.update_preview()
        self.set_status(f"Cuenta guardada en {cfg_path} (sin contraseña).")
        messagebox.showinfo(
            "Cuenta guardada",
            f"Se creó/actualizó:\n{cfg_path}\n\nUsuario: {u}\nEstado: {'Sesión ya vinculada' if keep_saved else 'Escanea QR solo en la próxima descarga'}\n\nPor seguridad este archivo NO contiene contraseña.",
        )

    def clear_steam_account_cfg(self) -> None:
        out_dir = self._current_out_dir()
        cfg = out_dir / "cuenta_steam.cfg"
        if cfg.is_file():
            try:
                cfg.unlink()
            except OSError as exc:
                messagebox.showerror("Error", str(exc))
                return
        self.user_var.set("")
        self.refresh_cfg_status()
        self.update_preview()
        self.set_status("Archivo cuenta_steam.cfg eliminado.")
        messagebox.showinfo(
            "Sesión cerrada localmente",
            "Se eliminó cuenta_steam.cfg.\n\nSi quieres revocar también el token en los servidores de Valve, entra en Steam → Detalles de cuenta → Seguridad → Desautorizar dispositivos.",
        )

    def open_find_version_guide_dialog(self) -> None:
        app = self.current_app or {}
        aid = str(app.get("app_id") or "945360")
        name = str(app.get("name") or "Among Us")
        depots = app.get("depots") or []
        main_dep = next((d for d in depots if not d.get("is_shared") and d.get("os") in ("", "windows", None)), None)
        if not main_dep:
            main_dep = next((d for d in depots if not d.get("is_shared")), None)
        did = str(main_dep.get("depot_id")) if main_dep else ("945361" if aid == "945360" else "")

        dlg = tk.Toplevel(self)
        dlg.title("Cómo buscar una versión que no aparece — RetroDepot")
        dlg.configure(bg=BG_ROOT)
        dlg.geometry("760x560")
        dlg.transient(self)

        frm = ttk.Frame(dlg, style="Card.TFrame", padding=16)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(
            frm,
            text=f"Cómo encontrar versiones antiguas de {name} (AppID {aid}" + (f" · Depot {did})" if did else ")"),
            background=BG_CARD,
            foreground=TEXT_MAIN,
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        guide_text = (
            "Steam no tiene una API pública con el historial de parches antiguos. "
            "Con estos 4 pasos encuentras el ManifestID real de CUALQUIER juego y año:\n\n"
            "1) AVERIGUA LA FECHA DEL PARCHE\n"
            "   SteamDB ordena las versiones por fecha, no por número. Abre «Notas de parche»\n"
            "   y anota el día exacto (ejemplo: Among Us v2021.6.30s salió el 7 de julio de 2021).\n\n"
            "2) INICIA SESIÓN GRATIS EN STEAMDB (¡CLAVE!)\n"
            "   Sin iniciar sesión, SteamDB SOLO muestra los últimos 10 manifiestos.\n"
            "   Pulsa el botón verde «Sign in through Steam» (OpenID oficial de Valve, solo lectura)\n"
            "   para desbloquear todo el historial desde el día de lanzamiento.\n\n"
            "3) COPIA EL MANIFESTID (O VARIAS FILAS DE LA TABLA)\n"
            "   Ejemplo real: 7 July 2021  →  3510344350358296660 (17–19 dígitos).\n"
            "   También puedes elegir Copy format → Steam console para copiar «download_depot ...».\n"
            "   Si el juego separa datos base, .exe e idioma en varios depots, copia la misma fecha en cada uno.\n\n"
            "4) PÉGALO EN RETRODEPOT\n"
            "   Usa «Importar lote SteamDB...» para pegar comandos o tablas copiadas tal cual desde SteamDB,\n"
            "   o «+ Manual» para una sola versión."
        )
        txt = tk.Text(frm, bg=BG_INPUT, fg=TEXT_MAIN, relief="flat", wrap="word", font=("Segoe UI", 10), height=18, padx=12, pady=10)
        txt.insert("1.0", guide_text)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True, pady=(0, 10))

        row_a = ttk.Frame(frm, style="Card.TFrame")
        row_a.pack(fill="x", pady=(0, 6))
        man_url = f"https://steamdb.info/depot/{did}/manifests/" if did else f"https://steamdb.info/app/{aid}/depots/"
        ttk.Button(row_a, text="1. SteamDB Manifests ↗", style="Accent.TButton", command=lambda: webbrowser.open(man_url)).pack(side="left", padx=(0, 6))
        ttk.Button(row_a, text="Notas de parche ↗", style="Ghost.TButton", command=lambda: webbrowser.open(f"https://steamdb.info/app/{aid}/patchnotes/")).pack(side="left", padx=(0, 6))
        ttk.Button(row_a, text="Guías Steam ↗", style="Ghost.TButton", command=lambda: webbrowser.open(f"https://steamcommunity.com/app/{aid}/guides/?searchText=manifest")).pack(side="left", padx=(0, 6))
        ttk.Button(row_a, text="Google: download_depot ↗", style="Ghost.TButton", command=lambda: webbrowser.open(f"https://www.google.com/search?q=download_depot+{aid}+manifest")).pack(side="left", padx=(0, 6))
        ttk.Button(row_a, text="GitHub mods ↗", style="Ghost.TButton", command=lambda: webbrowser.open(f"https://github.com/search?q={urllib.parse.quote(f'\"{did or aid}\" manifest')}&type=code")).pack(side="left")

        row_b = ttk.Frame(frm, style="Card.TFrame")
        row_b.pack(fill="x")
        ttk.Button(
            row_b,
            text="Abrir «Importar lote SteamDB»...",
            style="Accent.TButton",
            command=lambda: (dlg.destroy(), self.open_batch_import_dialog()),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(row_b, text="Cerrar", style="Ghost.TButton", command=dlg.destroy).pack(side="right")

    def _build_dd_invocations(self, binary: str) -> list[list[str]]:
        out_base = self._current_out_dir()
        mode = self.auth_var.get()
        cfg = read_saved_steam_cfg(out_base)
        u_clean = sanitize_steam_user(self.user_var.get()) or cfg.get("STEAM_USER", "")
        is_first_saved_link = False
        auth_args: list[str] = []
        subsequent_auth_args: list[str] | None = None
        if mode == "saved":
            if u_clean and cfg.get("SESSION_SAVED") == "1" and cfg.get("STEAM_USER") == u_clean:
                auth_args = ["-username", u_clean, "-remember-password"]
            elif u_clean:
                # 1.ª descarga vincula el token con QR y las siguientes de la cola reutilizan -username
                is_first_saved_link = True
                auth_args = ["-qr", "-remember-password"]
                subsequent_auth_args = ["-username", u_clean, "-remember-password"]
            else:
                auth_args = ["-qr", "-remember-password"]
        elif mode == "qr":
            auth_args.append("-qr")
            if self.remember_var.get():
                auth_args.append("-remember-password")
        else:
            u = u_clean or "TU_USUARIO_STEAM"
            auth_args.extend(["-username", u])
            if self.remember_var.get():
                auth_args.append("-remember-password")
        self._last_saved_link_info = (out_base / "cuenta_steam.cfg", u_clean, binary) if is_first_saved_link and u_clean else None
        extra: list[str] = ["-validate"] if self.validate_var.get() else []
        th = self.dd_threads_var.get().strip() if hasattr(self, "dd_threads_var") else "8"
        if th.isdigit() and th != "8":
            extra.extend(["-max-downloads", th])
        osv = self.dd_os_var.get().strip() if hasattr(self, "dd_os_var") else "auto"
        if osv in ("windows", "linux", "macos"):
            extra.extend(["-os", osv])
        if hasattr(self, "all_archs_var") and self.all_archs_var.get():
            extra.append("-all-archs")
        else:
            av = self.dd_arch_var.get().strip() if hasattr(self, "dd_arch_var") else "auto"
            if av in ("32", "64"):
                extra.extend(["-osarch", av])
        if hasattr(self, "all_langs_var") and self.all_langs_var.get():
            extra.append("-all-languages")
        else:
            lv = self.dd_lang_var.get().strip() if hasattr(self, "dd_lang_var") else "auto"
            if lv and lv != "auto":
                extra.extend(["-language", lv])
        global_bp = self.dd_bpwd_var.get().strip() if hasattr(self, "dd_bpwd_var") else ""

        by_app: dict[str, list[dict]] = {}
        for it in self.queue:
            by_app.setdefault(it["app_id"], []).append(it)

        cmds: list[list[str]] = []

        def _pick_auth() -> list[str]:
            if subsequent_auth_args and cmds:
                return subsequent_auth_args
            return auth_args

        for aid, items in by_app.items():
            inst = re.sub(r'[<>:"/\\|?*]', "", items[0]["installdir"]).strip() or f"app_{aid}"
            tag = re.sub(r"[^A-Za-z0-9._\-]", "_", items[0]["branch"] or "legacy")
            dest = str(out_base / f"{inst}_{tag}")
            branches = [x for x in items if x["mode"] == "branch"]
            manifests = [x for x in items if x["mode"] != "branch"]
            for bi in branches:
                bdest = str(out_base / f"{inst}_{bi['branch']}")
                bp = (bi.get("branch_password") or global_bp).strip()
                bp_args = ["-branchpassword", bp] if bp else []
                cmds.append([binary, "-app", aid, "-branch", bi["branch"], *bp_args, "-dir", bdest, *_pick_auth(), *extra])
            wm = [x for x in manifests if x["manifest_id"]]
            bp_m = ["-branchpassword", global_bp] if global_bp else []
            if self.combine_var.get() and len(wm) > 1:
                cmds.append([binary, "-app", aid, "-depot", *(x["depot_id"] for x in wm), "-manifest", *(x["manifest_id"] for x in wm), *bp_m, "-dir", dest, *_pick_auth(), *extra])
            else:
                for x in wm:
                    cmds.append([binary, "-app", aid, "-depot", x["depot_id"], "-manifest", x["manifest_id"], *bp_m, "-dir", dest, *_pick_auth(), *extra])
            for x in [m for m in manifests if not m["manifest_id"]]:
                cmds.append([binary, "-app", aid, "-depot", x["depot_id"], *bp_m, "-dir", dest, *_pick_auth(), *extra])
        return cmds

    def update_preview(self) -> None:
        self.user_entry.configure(state="normal" if self.auth_var.get() in ("username", "saved") else "disabled")
        self.preview_txt.delete("1.0", "end")
        if not self.queue:
            self.preview_txt.insert("1.0", "# Añade depots o una rama desde la pestaña '1. Buscar y Depots'.")
            return
        dd = find_depotdownloader(self._current_out_dir())
        bname = str(dd) if dd else str(self._current_out_dir() / "depotdownloader_bin" / ("DepotDownloader.exe" if platform.system() == "Windows" else "DepotDownloader"))
        lines = ["# --- DepotDownloader (recomendado · binario compartido para reutilizar token) ---"]
        for cmd in self._build_dd_invocations(bname):
            lines.append(" ".join(f'"{c}"' if " " in c else c for c in cmd))
        console = [f"download_depot {x['app_id']} {x['depot_id']} {x['manifest_id']}".strip() for x in self.queue if x["mode"] != "branch" and x["depot_id"]]
        if console:
            lines.append("\n# --- Consola oficial de Steam (steam://open/console) ---")
            lines.extend(console)
        self.preview_txt.insert("1.0", "\n".join(lines))

    def copy_preview(self) -> None:
        txt = self.preview_txt.get("1.0", "end").strip()
        if not txt:
            return
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.set_status("Comandos copiados al portapapeles.")

    def install_dd_official(self) -> None:
        sysname = platform.system()
        mach = platform.machine().lower()
        asset_map = {
            ("Windows", "amd64"): "DepotDownloader-windows-x64.zip",
            ("Windows", "x86_64"): "DepotDownloader-windows-x64.zip",
            ("Windows", "arm64"): "DepotDownloader-windows-arm64.zip",
            ("Linux", "x86_64"): "DepotDownloader-linux-x64.zip",
            ("Linux", "aarch64"): "DepotDownloader-linux-arm64.zip",
            ("Darwin", "arm64"): "DepotDownloader-macos-arm64.zip",
            ("Darwin", "x86_64"): "DepotDownloader-macos-x64.zip",
        }
        asset_name = asset_map.get((sysname, mach))
        if not asset_name:
            webbrowser.open("https://github.com/SteamRE/DepotDownloader/releases/latest")
            return

        dest_dir = self._current_out_dir() / "depotdownloader_bin"
        if not messagebox.askyesno("Descargar DepotDownloader", f"Se descargará el binario oficial '{asset_name}' desde GitHub (SteamRE/DepotDownloader) en:\n{dest_dir}\n\n(Carpeta compartida para reutilizar tu sesión guardada sin repetir QR.)\n\n¿Continuar?"):
            return

        self.set_status(f"Descargando {asset_name} desde GitHub oficial...")

        def worker() -> None:
            try:
                rel = http_get_json(GITHUB_DD_API, timeout=15)
                url = next((a["browser_download_url"] for a in rel.get("assets", []) if a["name"] == asset_name), None)
                if not url:
                    raise RuntimeError(f"No se encontró {asset_name} en la última release.")
                dest_dir.mkdir(parents=True, exist_ok=True)
                zip_path = dest_dir / asset_name
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r, open(zip_path, "wb") as f:
                    shutil.copyfileobj(r, f)
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(dest_dir)
                zip_path.unlink(missing_ok=True)
                exe = dest_dir / ("DepotDownloader.exe" if sysname == "Windows" else "DepotDownloader")
                if sysname != "Windows" and exe.exists():
                    os.chmod(exe, 0o755)
                self.after(0, self.refresh_dd_status)
                self.after(0, self.update_preview)
                self.set_status(f"DepotDownloader {rel.get('tag_name')} instalado correctamente en {dest_dir}")
                self.after(0, lambda: messagebox.showinfo("Instalado", f"DepotDownloader {rel.get('tag_name')} listo en:\n{exe}"))
            except Exception as exc:
                self.set_status(f"Error instalando DepotDownloader: {exc}")
                self.after(0, lambda: messagebox.showerror("Error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def run_depotdownloader(self) -> None:
        if not self.queue:
            messagebox.showinfo("Cola vacía", "Añade al menos un depot o rama primero.")
            return
        out_dir = self._current_out_dir()
        dd = find_depotdownloader(out_dir)
        if not dd:
            if messagebox.askyesno("Falta DepotDownloader", f"DepotDownloader no está instalado todavía en {out_dir / 'depotdownloader_bin'}.\n¿Quieres descargarlo ahora desde GitHub oficial?"):
                self.install_dd_official()
            return
        if self.auth_var.get() == "saved":
            u = sanitize_steam_user(self.user_var.get())
            if u:
                prev = read_saved_steam_cfg(out_dir)
                keep_saved = (prev.get("STEAM_USER") == u and prev.get("SESSION_SAVED") == "1")
                write_saved_steam_cfg(out_dir, u, session_saved=keep_saved, dd_bin=str(dd))
                self.refresh_cfg_status()
        self._last_saved_link_info = None
        cmds = self._build_dd_invocations(str(dd))
        try:
            launch_batch_in_terminal(cmds, mark_cfg_saved=self._last_saved_link_info)
            self.set_status(f"Terminal lanzada con {len(cmds)} trabajo(s) en cola.")
        except Exception as exc:
            messagebox.showerror("Error al abrir terminal", str(exc))

    def export_script(self) -> None:
        if not self.queue:
            messagebox.showinfo("Cola vacía", "Añade al menos un depot o rama primero.")
            return
        is_win = platform.system() == "Windows"
        ext = ".bat" if is_win else ".sh"
        path = filedialog.asksaveasfilename(defaultextension=ext, initialfile=f"retrodepot_descarga{ext}")
        if not path:
            return
        dd = find_depotdownloader()
        bname = str(dd) if dd else ("DepotDownloader.exe" if is_win else "DepotDownloader")
        cmds = self._build_dd_invocations(bname)
        if path.lower().endswith(".bat"):
            body = [
                "@echo off",
                "setlocal EnableDelayedExpansion",
                'cd /d "%~dp0"',
                "title RetroDepot - Descarga oficial",
            ]
            for idx, c in enumerate(cmds, 1):
                body.append(f"echo [{idx}/{len(cmds)}] Iniciando descarga...")
                body.append(" ".join(f'"{x}"' if " " in x else x for x in c))
                body.append('if errorlevel 1 (')
                body.append("    echo [ERROR] La descarga devolvio un error. Revisa que DepotDownloader.exe exista y poseas el juego.")
                body.append("    pause")
                body.append("    exit /b 1")
                body.append(")")
            body.extend(["echo [LISTO] Descarga completada.", "pause", "endlocal"])
            Path(path).write_text("\r\n".join(body) + "\r\n", encoding="utf-8")
        else:
            import shlex

            body = ["#!/usr/bin/env bash", "set -euo pipefail"]
            for c in cmds:
                body.append(" ".join(shlex.quote(x) for x in c))
            p = Path(path)
            p.write_text("\n".join(body) + "\n", encoding="utf-8")
            os.chmod(p, 0o755)
        self.set_status(f"Script exportado a {path}")

    # ---------------- TAB 3: LOCAL STEAM ----------------
    def refresh_local_steam(self, extra: list[Path] | None = None) -> None:
        self.acf_tree.delete(*self.acf_tree.get_children())
        self.acf_rows.clear()
        libs = detect_steam_libraries()
        if extra:
            for e in extra:
                if e not in libs and e.is_dir():
                    libs.append(e)
        count = 0
        for lib in libs:
            for acf in sorted(lib.glob("appmanifest_*.acf")):
                try:
                    info = read_acf_summary(acf)
                    key = str(acf)
                    self.acf_rows[key] = info
                    self.acf_tree.insert(
                        "",
                        "end",
                        iid=key,
                        values=(
                            info["appid"],
                            info["name"],
                            info["buildid"],
                            info["state_flags"],
                            "Solo al abrir" if info["auto_update"] == "1" else "Automática",
                            "🔒 Bloqueado" if info["readonly"] else "Editable",
                            str(lib),
                        ),
                    )
                    count += 1
                except OSError:
                    continue
        if count == 0:
            self.set_status("No se detectaron bibliotecas locales de Steam automáticamente. Puedes añadir una carpeta steamapps manualmente.")

    def add_custom_steamapps(self) -> None:
        d = filedialog.askdirectory(title="Selecciona una carpeta steamapps")
        if d:
            self.refresh_local_steam(extra=[Path(d)])

    def toggle_acf(self, lock: bool) -> None:
        sel = self.acf_tree.selection()
        if not sel:
            messagebox.showinfo("Selecciona un juego", "Elige un juego de la lista.")
            return
        for key in sel:
            info = self.acf_rows.get(key)
            if not info:
                continue
            try:
                set_file_readonly(info["path"], lock)
            except Exception as exc:
                messagebox.showerror("Error de permisos", f"No se pudo modificar {info['path']}:\n{exc}")
                return
        self.refresh_local_steam()
        self.set_status("Archivo appmanifest bloqueado (solo lectura)." if lock else "Archivo appmanifest desbloqueado.")

    def patch_selected_acf(self) -> None:
        sel = self.acf_tree.selection()
        if not sel:
            messagebox.showinfo("Selecciona un juego", "Elige un juego de la lista.")
            return
        if not messagebox.askyesno(
            "Parchear appmanifest_*.acf",
            "Se creará una copia de seguridad (.bak) y se establecerá:\n"
            "  • StateFlags = \"4\" (instalado)\n"
            "  • AutoUpdateBehavior = \"1\" (actualizar solo al abrir)\n\n"
            "Asegúrate de tener Steam cerrado. ¿Continuar?",
        ):
            return
        for key in sel:
            info = self.acf_rows.get(key)
            if not info:
                continue
            p: Path = info["path"]
            was_locked = info["readonly"]
            try:
                if was_locked:
                    set_file_readonly(p, False)
                orig = p.read_text(encoding="utf-8", errors="replace")
                bak = p.with_suffix(".acf.bak")
                if not bak.exists():
                    bak.write_text(orig, encoding="utf-8")
                patched = re.sub(r'("AutoUpdateBehavior"\s+)"[^"]*"', r'\1"1"', orig)
                patched = re.sub(r'("StateFlags"\s+)"[^"]*"', r'\1"4"', patched)
                p.write_text(patched, encoding="utf-8")
                if was_locked:
                    set_file_readonly(p, True)
            except Exception as exc:
                messagebox.showerror("Error", f"No se pudo parchear {p}:\n{exc}")
                return
        self.refresh_local_steam()
        self.set_status("Archivo(s) .acf parcheados correctamente (copia .bak conservada).")

    def load_from_acf(self) -> None:
        sel = self.acf_tree.selection()
        if not sel:
            return
        info = self.acf_rows.get(sel[0])
        if info and info["appid"].isdigit():
            self.nb.select(self.tab_explore)
            self.load_app(info["appid"])

    def backup_acf_game(self) -> None:
        sel = self.acf_tree.selection()
        if not sel:
            return
        info = self.acf_rows.get(sel[0])
        if not info or not info["installdir"]:
            return
        game_dir = info["path"].parent / "common" / info["installdir"]
        if not game_dir.is_dir():
            messagebox.showwarning("No encontrado", f"No existe la carpeta:\n{game_dir}")
            return
        bak = game_dir.parent / f"{game_dir.name}_backup_{time.strftime('%Y%m%d_%H%M%S')}"
        if not messagebox.askyesno("Copia de seguridad", f"Se renombrará la carpeta actual para conservarla sin duplicar espacio:\n\n{game_dir}\n→ {bak}\n\n¿Continuar?"):
            return
        try:
            game_dir.rename(bak)
            messagebox.showinfo("Hecho", f"Copia guardada en:\n{bak}")
        except OSError as exc:
            messagebox.showerror("Error", f"Cierra Steam o el juego antes de renombrar:\n{exc}")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        app = RetroDepotApp()
        app.mainloop()
    except Exception as exc:
        import traceback

        tb = traceback.format_exc()
        print(f"\n[ERROR FATAL] RetroDepot Desktop fallo al iniciar:\n{tb}", file=sys.stderr, flush=True)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Error fatal en RetroDepot", f"{exc}\n\nRevisa la consola CMD para ver el detalle completo.")
            root.destroy()
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
