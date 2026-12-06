#!/usr/bin/env python3
"""
RetroDepot — Servidor Web + API local (Python 3 stdlib, cero dependencias externas).

Ofrece:
  - Búsqueda de juegos en Steam y consulta pública de depots/ramas (SteamCMD PICS API).
  - Soporte para juegos retirados de la tienda (delisted) mediante AppID si son de tu propiedad.
  - Generación y descarga segura de scripts .bat, .ps1, .sh y scripts de desbloqueo.
  - Analizador de archivos appmanifest_*.acf (Valve KeyValues / VDF).
  - Base de datos SQLite local para perfiles/marcadores de versiones guardadas.
  - Descarga del paquete de escritorio nativo (RetroDepot-Desktop.zip).
"""

from __future__ import annotations

import gzip
import io
import json
import mimetypes
import os
import platform
import re
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from script_gen import DEFAULT_DD_VERSION, generate_account_setup_bat, generate_all_scripts, parse_vdf_acf

IS_FROZEN = bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))
BASE_DIR = Path(getattr(sys, "_MEIPASS")) if IS_FROZEN else Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DESKTOP_DIR = BASE_DIR / "desktop"
_env_data_dir = os.environ.get("RETRODEPOT_DATA_DIR", "").strip()
if _env_data_dir:
    DATA_DIR = Path(_env_data_dir).expanduser()
elif IS_FROZEN:
    DATA_DIR = Path.home() / ".retrodepot" / "data"
else:
    DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "retrodepot.db"
CATALOG_PATH = BASE_DIR / "manifests_catalog.json"
BETA_CODES_PATH = BASE_DIR / "beta_codes_catalog.json"
STEAM_INDEX_PATH = BASE_DIR / "steam_games_index.tsv.gz"

_steam_index_lock = threading.Lock()
_steam_index_rows: list[tuple[str, str, str]] | None = None  # (appid_str, name, name_lower)
_steam_index_az: list[tuple[str, str, str]] | None = None
_steam_index_map: dict[str, str] | None = None


def get_steam_index_map() -> dict[str, str]:
    global _steam_index_map
    if _steam_index_map is not None:
        return _steam_index_map
    rows = load_steam_games_index()
    with _steam_index_lock:
        if _steam_index_map is None:
            _steam_index_map = {aid: nm for aid, nm, _ in rows}
    return _steam_index_map


def load_steam_games_index() -> list[tuple[str, str, str]]:
    global _steam_index_rows
    if _steam_index_rows is not None:
        return _steam_index_rows
    with _steam_index_lock:
        if _steam_index_rows is not None:
            return _steam_index_rows
        rows: list[tuple[str, str, str]] = []
        if STEAM_INDEX_PATH.is_file():
            try:
                raw = gzip.decompress(STEAM_INDEX_PATH.read_bytes()).decode("utf-8", errors="replace")
                for line in raw.splitlines():
                    tab = line.find("\t")
                    if tab > 0:
                        aid = line[:tab]
                        nm = line[tab + 1 :]
                        if aid.isdigit() and nm:
                            rows.append((aid, nm, nm.lower()))
            except Exception:
                pass
        _steam_index_rows = rows
        return _steam_index_rows


def query_steam_directory(
    q: str = "",
    page: int = 1,
    per_page: int = 48,
    letter: str = "",
    sort: str = "verified",
) -> dict[str, Any]:
    global _steam_index_az
    rows = load_steam_games_index()
    total_index = len(rows)
    cat = load_static_catalog()
    per_page = max(12, min(120, int(per_page or 48)))
    page = max(1, int(page or 1))
    q_clean = (q or "").strip()
    ql = q_clean.lower()
    lt = (letter or "").strip().upper()
    sort_clean = sort if sort in ("verified", "appid", "newest", "az", "za") else "verified"

    # Seleccionar lista base según orden cuando no hay búsqueda
    if sort_clean in ("az", "za") and not ql:
        if _steam_index_az is None:
            with _steam_index_lock:
                if _steam_index_az is None:
                    _steam_index_az = sorted(rows, key=lambda r: (r[2], int(r[0])))
        base = _steam_index_az
    else:
        base = rows

    if lt:
        if lt == "0-9":
            base = [r for r in base if r[2] and not ("a" <= r[2][0] <= "z")]
        elif len(lt) == 1 and "A" <= lt <= "Z":
            llc = lt.lower()
            base = [r for r in base if r[2].startswith(llc)]

    if ql:
        tokens = [t for t in ql.split() if t]
        if q_clean.isdigit():
            exact: list[tuple[str, str, str]] = []
            partial: list[tuple[str, str, str]] = []
            for r in base:
                if r[0] == q_clean:
                    exact.append(r)
                elif q_clean in r[0] or ql in r[2]:
                    partial.append(r)
            matched = exact + partial
        elif len(tokens) == 1:
            tok = tokens[0]
            starts: list[tuple[str, str, str]] = []
            contains: list[tuple[str, str, str]] = []
            for r in base:
                nl = r[2]
                if nl.startswith(tok):
                    starts.append(r)
                elif tok in nl:
                    contains.append(r)
            starts.sort(key=lambda r: (0 if r[0] in cat else 1, len(r[1]), r[2]))
            contains.sort(key=lambda r: (0 if r[0] in cat else 1, r[2]))
            matched = starts + contains
        else:
            matched = [r for r in base if all(t in r[2] or t == r[0] for t in tokens)]
            matched.sort(key=lambda r: (0 if r[0] in cat else 1, 0 if r[2].startswith(tokens[0]) else 1, r[2]))
    else:
        if sort_clean == "za":
            matched = list(reversed(base))
        elif sort_clean == "newest":
            matched = list(reversed(base))
        elif sort_clean == "verified":
            in_cat = [r for r in base if r[0] in cat]
            in_cat.sort(key=lambda r: (0 if r[0] == "105600" else 1, -len(cat.get(r[0]) or ()), r[2]))
            rest = [r for r in base if r[0] not in cat]
            matched = in_cat + rest
        else:
            matched = base

    total_matching = len(matched)
    total_pages = max(1, (total_matching + per_page - 1) // per_page)
    if page > total_pages:
        page = total_pages
    start = (page - 1) * per_page
    chunk = matched[start : start + per_page]

    items = []
    for aid, nm, _ in chunk:
        vers = cat.get(aid)
        if vers:
            has_sdb = any(str(e.get("source") or "") != "Valve Steam PICS" for e in vers)
            items.append(
                {
                    "app_id": aid,
                    "name": nm,
                    "image": f"/api/image/{aid}",
                    "has_catalog": True,
                    "version_count": len(vers),
                    "has_steamdb": has_sdb,
                    "preview_versions": [str(e.get("version") or "") for e in vers[:3]],
                }
            )
        else:
            items.append(
                {
                    "app_id": aid,
                    "name": nm,
                    "image": f"/api/image/{aid}",
                    "has_catalog": False,
                    "version_count": 0,
                    "has_steamdb": False,
                    "preview_versions": [],
                }
            )
    return {
        "total_index": total_index,
        "total_matching": total_matching,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "items": items,
    }


def load_static_catalog() -> dict[str, list[dict[str, Any]]]:
    try:
        if CATALOG_PATH.is_file():
            raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except Exception:
        pass
    return {}


def load_beta_codes_data() -> dict[str, Any]:
    try:
        if BETA_CODES_PATH.is_file():
            raw = json.loads(BETA_CODES_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except Exception:
        pass
    return {"games_meta": {}, "official_beta_codes": []}


def get_official_beta_codes(app_id: str) -> list[dict[str, Any]]:
    data = load_beta_codes_data()
    return [c for c in (data.get("official_beta_codes") or []) if str(c.get("app_id")) == str(app_id)]


def _invalidate_catalog_cache() -> None:
    with _cache_lock:
        for k in [key for key in _cache if key.startswith("catalog_summary")]:
            _cache.pop(k, None)


def build_catalog_summary() -> dict[str, Any]:
    mtime = CATALOG_PATH.stat().st_mtime_ns if CATALOG_PATH.is_file() else 0
    ckey = f"catalog_summary:{mtime}"
    cached = cache_get(ckey)
    if cached:
        return cached
    cat = load_static_catalog()
    bdata = load_beta_codes_data()
    meta = bdata.get("games_meta") or {}
    codes = bdata.get("official_beta_codes") or []
    codes_by_app: dict[str, list[dict[str, Any]]] = {}
    for c in codes:
        codes_by_app.setdefault(str(c.get("app_id") or ""), []).append(c)

    # Contar también versiones custom guardadas por el usuario en SQLite
    custom_counts: dict[str, int] = {}
    with _db_lock:
        conn = get_db()
        try:
            for row in conn.execute("SELECT app_id, COUNT(*) AS cnt FROM custom_versions GROUP BY app_id").fetchall():
                custom_counts[str(row["app_id"])] = int(row["cnt"])
        finally:
            conn.close()

    all_ids = list(dict.fromkeys(list(cat.keys()) + list(custom_counts.keys())))
    games: list[dict[str, Any]] = []
    total_versions = 0
    total_manifests = 0
    for aid in all_ids:
        entries = cat.get(aid) or []
        ccount = custom_counts.get(aid, 0)
        vcount = len(entries) + ccount
        mcount = sum(len(e.get("depots") or {}) for e in entries)
        total_versions += vcount
        total_manifests += mcount
        tags = sorted({str(e.get("tag") or "Clásica") for e in entries if e.get("tag")})
        os_set = sorted({str(e.get("os") or "windows") for e in entries})
        has_steamdb = any(str(e.get("source") or "") != "Valve Steam PICS" for e in entries)
        has_pics = any(str(e.get("source") or "") == "Valve Steam PICS" for e in entries)
        app_codes = codes_by_app.get(aid) or []
        has_active_code = any(c.get("status") == "active" for c in app_codes)
        info = meta.get(aid) or {}
        games.append(
            {
                "app_id": aid,
                "name": str(info.get("name") or f"App {aid}"),
                "genre": str(info.get("genre") or "Steam"),
                "image": f"/api/image/{aid}",
                "version_count": vcount,
                "custom_count": ccount,
                "manifest_count": mcount,
                "tags": tags,
                "os_list": os_set,
                "multi_os": ("multi" in os_set) or (len(os_set) > 1),
                "has_active_code": has_active_code,
                "has_steamdb": has_steamdb,
                "has_pics": has_pics,
                "preview_versions": [str(e.get("version") or "") for e in entries[:4]],
                "search_versions": " ".join(
                    f"{e.get('version', '')} {e.get('date', '')}" for e in entries
                ).lower(),
            }
        )
    games.sort(key=lambda g: (0 if g["app_id"] == "105600" else (1 if g["has_steamdb"] else 2), -g["version_count"], g["name"].lower()))
    summary = {
        "games": games,
        "official_beta_codes": codes,
        "stats": {
            "total_games": len(games),
            "total_steam_index": len(load_steam_games_index()),
            "total_versions": total_versions,
            "total_manifests": total_manifests,
            "total_custom": sum(custom_counts.values()),
            "active_beta_codes": sum(1 for c in codes if c.get("status") == "active"),
            "total_beta_codes": len(codes),
        },
    }
    cache_set(ckey, summary, ttl=120)
    return summary


def parse_bulk_versions(text: str, app_id: str, default_depot_id: str = "", default_os: str = "windows") -> list[dict[str, Any]]:
    """Extrae múltiples versiones históricas desde guías de Steam, tablas Markdown, Reddit o SteamDB."""
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    def_depot = re.sub(r"\D", "", default_depot_id or "")
    lines = (text or "").splitlines()
    for idx, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line or line.startswith("#") or re.fullmatch(r"[\|\-\:\s]+", line):
            continue
        date_m = re.search(r"\b(20\d{2}[-/]\d{1,2}(?:[-/]\d{1,2})?|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+20\d{2})\b", line, re.I)
        rel_date = date_m.group(1) if date_m else ""

        # 1) download_depot <app> <depot> <manifest>
        dd_m = re.search(r"download_depot\s+(\d{2,10})\s+(\d{2,10})\s+(\d{12,22})", line, re.I)
        if dd_m:
            did, mid = dd_m.group(2), dd_m.group(3)
            prefix = line[: dd_m.start()].strip(" |-:=•*>[]()")
            suffix = line[dd_m.end() :].strip(" |-:=•*>[]()")
            ver_label = (prefix or suffix or f"Build {mid[-6:]}")[:56]
            key = (ver_label.lower(), did, mid)
            if key not in seen:
                seen.add(key)
                results.append({"version": ver_label, "date": rel_date, "label": f"Importada (depot {did})", "os": default_os, "depots": {did: mid}})
            continue

        # 2) DepotDownloader -app <app> -depot <depot> -manifest <manifest>
        cl_dep = re.search(r"-depot\s+(\d{2,10})", line, re.I)
        cl_man = re.search(r"-manifest\s+(\d{12,22})", line, re.I)
        if cl_dep and cl_man:
            did, mid = cl_dep.group(1), cl_man.group(1)
            prefix = line.split("DepotDownloader", 1)[0].strip(" |-:=•*>[]()./\\")
            ver_label = (prefix if prefix and len(prefix) <= 45 else f"Build {mid[-6:]}")[:56]
            key = (ver_label.lower(), did, mid)
            if key not in seen:
                seen.add(key)
                results.append({"version": ver_label, "date": rel_date, "label": f"Importada CLI (depot {did})", "os": default_os, "depots": {did: mid}})
            continue

        # 3) Tablas Markdown / SteamDB / líneas "v1.4.5.1: 8782376101177180433" (requiere default_depot)
        man_m = re.search(r"\b(\d{14,22})\b", line)
        if man_m and def_depot:
            mid = man_m.group(1)
            # Normalizar fecha estilo SteamDB ("7 July 2021" -> "2021-07-07")
            iso_date = rel_date
            m_en_dt = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(20\d{2})$", rel_date)
            if m_en_dt:
                months_map = {
                    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
                    "jul": "07", "aug": "08", "sep": "09", "oct": "10", "nov": "11", "dec": "12",
                }
                mm_s = months_map.get(m_en_dt.group(2)[:3].lower())
                if mm_s:
                    iso_date = f"{m_en_dt.group(3)}-{mm_s}-{int(m_en_dt.group(1)):02d}"
            ver_m = re.search(r"\b(v?\d+(?:\.\d+){1,4}[a-z0-9._-]*|v\d{2,3}(?:\s*hotfix)?|patch\s*\d+(?:\.\d+)*|alpha\s*\d+(?:\.\d+)*|devblog\s*\d+)\b", line, re.I)
            if ver_m:
                ver_label = ver_m.group(1).strip()[:56]
            elif iso_date:
                ver_label = f"Build {iso_date}"
            else:
                cleaned = re.sub(r"\b\d{14,22}\b", "", line)
                cleaned = re.sub(r"[\|\t]+", " ", cleaned).strip(" -:=•*")
                ver_label = (cleaned[:48] if cleaned else f"Manifest {mid[-6:]}")
            key = (ver_label.lower(), def_depot, mid)
            if key not in seen:
                seen.add(key)
                results.append({"version": ver_label, "date": iso_date, "label": f"Importada de SteamDB / lista (línea {idx})", "os": default_os, "depots": {def_depot: mid}})
    return results[:200]


def get_historical_versions(app_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    # 1. Versiones personalizadas del usuario (SQLite)
    with _db_lock:
        conn = get_db()
        try:
            rows = conn.execute(
                "SELECT * FROM custom_versions WHERE app_id = ? ORDER BY created_at DESC, id DESC",
                (app_id,),
            ).fetchall()
            for r in rows:
                out.append(
                    {
                        "id": f"custom-{r['id']}",
                        "custom_id": r["id"],
                        "version": r["version"],
                        "date": r["release_date"],
                        "label": r["label"],
                        "source": "Guardada por ti",
                        "os": r["os"] or "windows",
                        "depots": json.loads(r["depots_json"] or "{}"),
                        "is_custom": True,
                    }
                )
        finally:
            conn.close()

    # 2. Catálogo verificado incluido (SteamDB / guías verificadas)
    cat = load_static_catalog().get(app_id) or []
    for idx, entry in enumerate(cat):
        if not isinstance(entry, dict) or not entry.get("depots"):
            continue
        out.append(
            {
                "id": f"cat-{app_id}-{idx}",
                "custom_id": None,
                "version": str(entry.get("version") or ""),
                "date": str(entry.get("date") or ""),
                "label": str(entry.get("label") or ""),
                "tag": str(entry.get("tag") or "Clásica"),
                "source": str(entry.get("source") or "SteamDB"),
                "os": str(entry.get("os") or "windows"),
                "depots": {str(k): str(v) for k, v in (entry.get("depots") or {}).items()},
                "is_custom": False,
            }
        )
    return out

USER_AGENT = "RetroDepot/1.0 (+official-steam-downgrader)"
MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB (soporta subir localconfig.vdf / listas grandes)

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
    "dutch": "Neerlandés",
    "turkish": "Turco",
    "czech": "Checo",
    "hungarian": "Húngaro",
    "swedish": "Sueco",
    "norwegian": "Noruego",
    "danish": "Danés",
    "finnish": "Finés",
    "ukrainian": "Ucraniano",
    "arabic": "Árabe",
    "thai": "Tailandés",
    "vietnamese": "Vietnamita",
}

FALLBACK_DD_RELEASE = {
    "tag_name": DEFAULT_DD_VERSION,
    "name": "DepotDownloader 3.4.0",
    "published_at": "2025-01-01T00:00:00Z",
    "html_url": f"https://github.com/SteamRE/DepotDownloader/releases/tag/{DEFAULT_DD_VERSION}",
    "assets": [
        {
            "name": "DepotDownloader-windows-x64.zip",
            "platform": "Windows (x64)",
            "recommended": True,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-windows-x64.zip",
        },
        {
            "name": "DepotDownloader-windows-arm64.zip",
            "platform": "Windows (ARM64)",
            "recommended": False,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-windows-arm64.zip",
        },
        {
            "name": "DepotDownloader-linux-x64.zip",
            "platform": "Linux / Steam Deck (x64)",
            "recommended": True,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-linux-x64.zip",
        },
        {
            "name": "DepotDownloader-linux-arm64.zip",
            "platform": "Linux (ARM64)",
            "recommended": False,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-linux-arm64.zip",
        },
        {
            "name": "DepotDownloader-macos-arm64.zip",
            "platform": "macOS (Apple Silicon M1–M4)",
            "recommended": True,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-macos-arm64.zip",
        },
        {
            "name": "DepotDownloader-macos-x64.zip",
            "platform": "macOS (Intel x64)",
            "recommended": False,
            "size": 0,
            "url": f"https://github.com/SteamRE/DepotDownloader/releases/download/{DEFAULT_DD_VERSION}/DepotDownloader-macos-x64.zip",
        },
    ],
}

# Caché en memoria simple con TTL y límite de tamaño
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}


def cache_get(key: str) -> Any | None:
    now = time.time()
    with _cache_lock:
        entry = _cache.get(key)
        if not entry:
            return None
        exp, val = entry
        if now > exp:
            _cache.pop(key, None)
            return None
        return val


def cache_set(key: str, val: Any, ttl: int = 600) -> None:
    with _cache_lock:
        if len(_cache) > 400:
            # Limpiar entradas expiradas o más antiguas
            now = time.time()
            expired = [k for k, (e, _) in _cache.items() if now > e]
            for k in expired:
                _cache.pop(k, None)
            if len(_cache) > 400:
                oldest = sorted(_cache.items(), key=lambda kv: kv[1][0])[:100]
                for k, _ in oldest:
                    _cache.pop(k, None)
        _cache[key] = (time.time() + ttl, val)


# ---------------- BASE DE DATOS SQLITE ----------------
_db_lock = threading.Lock()


def get_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _db_lock:
        conn = get_db()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    app_id TEXT NOT NULL,
                    app_name TEXT NOT NULL,
                    version_label TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '[]',
                    items_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    app_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    release_date TEXT NOT NULL DEFAULT '',
                    label TEXT NOT NULL DEFAULT '',
                    os TEXT NOT NULL DEFAULT 'windows',
                    depots_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS owned_games (
                    app_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'local',
                    installed INTEGER NOT NULL DEFAULT 0,
                    build_id TEXT NOT NULL DEFAULT '',
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    playtime_min INTEGER NOT NULL DEFAULT 0,
                    last_played INTEGER NOT NULL DEFAULT 0,
                    acf_path TEXT NOT NULL DEFAULT '',
                    acf_locked INTEGER NOT NULL DEFAULT 0,
                    installdir TEXT NOT NULL DEFAULT '',
                    library_path TEXT NOT NULL DEFAULT '',
                    updated_at INTEGER NOT NULL
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            if count == 0:
                now = int(time.time())
                # Perfiles de ejemplo 100% reales verificados contra Valve PICS (api.steamcmd.net)
                seeds = [
                    (
                        "Hollow Knight · 1.2.2.1 (Grimm Troupe / Speedrun)",
                        "367520",
                        "Hollow Knight",
                        "1.2.2.1 · Build 2272443",
                        "Versión clásica muy usada en speedrunning (All Glitches / NMG). Rama oficial disponible para propietarios en Steam.",
                        json.dumps(["Speedrun", "Windows", "Verificado"]),
                        json.dumps(
                            [
                                {
                                    "app_id": "367520",
                                    "app_name": "Hollow Knight",
                                    "installdir": "Hollow Knight",
                                    "depot_id": "367521",
                                    "manifest_id": "648876203478229944",
                                    "branch": "1.2.2.1",
                                    "label": "Contenido principal (Windows)",
                                    "mode": "manifest",
                                    "os": "windows",
                                    "language": "",
                                    "download_bytes": 1352630640,
                                    "size_bytes": 9569012393,
                                }
                            ]
                        ),
                        now - 7200,
                        now - 7200,
                    ),
                    (
                        "Stardew Valley · 1.5.6 (Mods clásicos SMAPI)",
                        "413150",
                        "Stardew Valley",
                        "legacy_1.5.6 · Build 8043676",
                        "Rama anterior a la 1.6 para conservar partidas con packs de mods SMAPI que aún no fueron actualizados.",
                        json.dumps(["Mods", "Windows", "Verificado"]),
                        json.dumps(
                            [
                                {
                                    "app_id": "413150",
                                    "app_name": "Stardew Valley",
                                    "installdir": "Stardew Valley",
                                    "depot_id": "413151",
                                    "manifest_id": "5609262347030774375",
                                    "branch": "legacy_1.5.6",
                                    "label": "Contenido principal (Windows)",
                                    "mode": "manifest",
                                    "os": "windows",
                                    "language": "",
                                    "download_bytes": 429122928,
                                    "size_bytes": 650810621,
                                }
                            ]
                        ),
                        now - 3600,
                        now - 3600,
                    ),
                    (
                        "Terraria · v1.3.0.8 (Era Lunacy / Clásico)",
                        "105600",
                        "Terraria",
                        "v1.3.0.8 · Build 18467854",
                        "Rama nostálgica oficial de la actualización 1.3 (Moon Lord original), ligera (~80 MB de descarga).",
                        json.dumps(["Clásico", "Windows", "Verificado"]),
                        json.dumps(
                            [
                                {
                                    "app_id": "105600",
                                    "app_name": "Terraria",
                                    "installdir": "Terraria",
                                    "depot_id": "105601",
                                    "manifest_id": "1296230003369412504",
                                    "branch": "v1.3.0.8",
                                    "label": "Contenido principal (Windows)",
                                    "mode": "manifest",
                                    "os": "windows",
                                    "language": "",
                                    "download_bytes": 84033024,
                                    "size_bytes": 104130628,
                                }
                            ]
                        ),
                        now - 1800,
                        now - 1800,
                    ),
                ]
                conn.executemany(
                    """
                    INSERT INTO profiles (name, app_id, app_name, version_label, notes, tags, items_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    seeds,
                )
            conn.commit()
        finally:
            conn.close()


def row_to_profile(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "app_id": row["app_id"],
        "app_name": row["app_name"],
        "version_label": row["version_label"],
        "notes": row["notes"],
        "tags": json.loads(row["tags"] or "[]"),
        "items": json.loads(row["items_json"] or "[]"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ---------------- CLIENTE HTTP PÚBLICO ----------------
def fetch_json(url: str, timeout: int = 10) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_latest_dd() -> dict[str, Any]:
    cached = cache_get("dd_latest")
    if cached:
        return cached
    try:
        rel = fetch_json("https://api.github.com/repos/SteamRE/DepotDownloader/releases/latest", timeout=8)
        tag = str(rel.get("tag_name") or DEFAULT_DD_VERSION)
        label_map = {
            "DepotDownloader-windows-x64.zip": ("Windows (x64)", True),
            "DepotDownloader-windows-arm64.zip": ("Windows (ARM64)", False),
            "DepotDownloader-linux-x64.zip": ("Linux / Steam Deck (x64)", True),
            "DepotDownloader-linux-arm64.zip": ("Linux (ARM64)", False),
            "DepotDownloader-linux-arm.zip": ("Linux (ARM 32-bit)", False),
            "DepotDownloader-macos-arm64.zip": ("macOS (Apple Silicon M1–M4)", True),
            "DepotDownloader-macos-x64.zip": ("macOS (Intel x64)", False),
            "DepotDownloader-framework.zip": ("Multiplataforma (.NET runtime)", False),
        }
        assets = []
        for a in rel.get("assets") or []:
            nm = str(a.get("name") or "")
            plat, rec = label_map.get(nm, (nm, False))
            assets.append(
                {
                    "name": nm,
                    "platform": plat,
                    "recommended": rec,
                    "size": int(a.get("size") or 0),
                    "url": str(a.get("browser_download_url") or ""),
                }
            )
        order = ["windows-x64", "linux-x64", "macos-arm64", "macos-x64", "windows-arm64", "linux-arm64", "linux-arm", "framework"]
        assets.sort(key=lambda x: next((i for i, k in enumerate(order) if k in x["name"]), 99))
        out = {
            "tag_name": tag,
            "name": str(rel.get("name") or tag),
            "published_at": str(rel.get("published_at") or ""),
            "html_url": str(rel.get("html_url") or f"https://github.com/SteamRE/DepotDownloader/releases/tag/{tag}"),
            "assets": assets,
            "live": True,
        }
        cache_set("dd_latest", out, ttl=1800)
        return out
    except Exception:
        fb = dict(FALLBACK_DD_RELEASE, live=False)
        cache_set("dd_latest", fb, ttl=300)
        return fb


def search_steam_games(query: str) -> dict[str, Any]:
    q = query.strip()
    if not q:
        return {"query": q, "items": [], "direct_app_id": None}

    # Detectar URL de Steam/SteamDB o AppID directo
    direct_id = None
    m_url = re.search(r"/(?:app)/(\d{1,10})", q)
    if m_url:
        direct_id = m_url.group(1)
    elif q.isdigit() and 1 <= len(q) <= 10:
        direct_id = q

    ckey = f"search:{q.lower()}"
    cached = cache_get(ckey)
    if cached:
        return cached

    items: list[dict[str, Any]] = []
    if not direct_id:
        try:
            url = f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote(q)}&l=spanish&cc=ES"
            data = fetch_json(url, timeout=8)
            for it in (data.get("items") or [])[:12]:
                aid = str(it.get("id") or "")
                if not aid.isdigit():
                    continue
                price_info = it.get("price") or {}
                items.append(
                    {
                        "app_id": aid,
                        "name": str(it.get("name") or f"App {aid}"),
                        "type": str(it.get("type") or "app"),
                        "image": f"/api/image/{aid}",
                        "platforms": it.get("platforms") or {},
                        "metascore": str(it.get("metascore") or ""),
                        "price_final": price_info.get("final"),
                    }
                )
        except Exception:
            pass
        # Completar con el índice local de 204.134 juegos reales (cubre juegos retirados/delisted y modo rápido)
        if len(items) < 10 and len(q) >= 2:
            local_res = query_steam_directory(q=q, page=1, per_page=15, sort="verified")
            existing_ids = {str(x["app_id"]) for x in items}
            for li in local_res.get("items") or []:
                if li["app_id"] not in existing_ids:
                    existing_ids.add(li["app_id"])
                    items.append(
                        {
                            "app_id": li["app_id"],
                            "name": li["name"],
                            "type": "app",
                            "image": li["image"],
                            "platforms": {},
                            "metascore": "",
                            "price_final": None,
                        }
                    )
                if len(items) >= 16:
                    break

    out = {"query": q, "items": items, "direct_app_id": direct_id}
    cache_set(ckey, out, ttl=600)
    return out


def fetch_app_details(app_id: str) -> dict[str, Any]:
    ckey = f"app:{app_id}"
    cached = cache_get(ckey)
    if cached:
        return cached

    # 1. Consultar Valve PICS vía SteamCMD API (funciona incluso en juegos retirados/delisted)
    pics_raw = fetch_json(f"https://api.steamcmd.net/v1/info/{app_id}", timeout=12)
    info = (pics_raw.get("data") or {}).get(app_id)
    if not info or not isinstance(info, dict):
        raise KeyError(f"No se encontraron metadatos públicos para el AppID {app_id}.")

    common = info.get("common") or {}
    config = info.get("config") or {}
    depots_raw = info.get("depots") or {}
    branches_raw = depots_raw.get("branches") or {}

    # 2. Enriquecer con Steam Store API (para saber si sigue en tienda o está retirado)
    store_data: dict[str, Any] = {}
    in_store = False
    try:
        st = fetch_json(f"https://store.steampowered.com/api/appdetails?appids={app_id}&l=spanish&cc=ES", timeout=7)
        entry = st.get(app_id) or {}
        if entry.get("success") and isinstance(entry.get("data"), dict):
            store_data = entry["data"]
            in_store = not bool(store_data.get("is_delisted"))
    except Exception:
        store_data = {}

    name = str(store_data.get("name") or common.get("name") or f"App {app_id}")
    app_type = str(common.get("type") or store_data.get("type") or "Game")
    installdir = str(config.get("installdir") or name)
    oslist_raw = str(common.get("oslist") or "")
    platforms = [p.strip().lower() for p in oslist_raw.split(",") if p.strip()]
    if not platforms and isinstance(store_data.get("platforms"), dict):
        platforms = [k for k, v in store_data["platforms"].items() if v]

    # Ramas / versiones
    branches: list[dict[str, Any]] = []
    for bname, bval in branches_raw.items():
        if not isinstance(bval, dict):
            continue
        tu = bval.get("timeupdated") or bval.get("timebuildupdated")
        tb = bval.get("timebuildupdated")
        branches.append(
            {
                "name": str(bname),
                "buildid": str(bval.get("buildid") or ""),
                "timeupdated": int(tu) if str(tu or "").isdigit() else None,
                "timebuildupdated": int(tb) if str(tb or "").isdigit() else None,
                "description": str(bval.get("description") or "").strip(),
                "pwdrequired": str(bval.get("pwdrequired") or "") in ("1", "true", "True"),
                "is_public": str(bname) == "public",
            }
        )

    # Ordenar: public primero, luego por fecha descendente (y nombre)
    branches.sort(key=lambda b: (0 if b["is_public"] else 1, -(b["timeupdated"] or 0), b["name"].lower()))

    # Depots
    depots: list[dict[str, Any]] = []
    for dk, dv in depots_raw.items():
        if not dk.isdigit() or not isinstance(dv, dict):
            continue
        cfg = dv.get("config") if isinstance(dv.get("config"), dict) else {}
        os_val = str(cfg.get("oslist") or "").lower()
        arch_val = str(cfg.get("osarch") or "")
        lang_val = str(cfg.get("language") or "").lower()
        dlc_id = str(dv.get("dlcappid") or "")
        from_app = str(dv.get("depotfromapp") or "")
        is_shared = str(dv.get("sharedinstall") or "") == "1" or from_app == "228980"
        manifests_map: dict[str, dict[str, Any]] = {}
        raw_manifests = dv.get("manifests") if isinstance(dv.get("manifests"), dict) else {}
        for mb, mv in raw_manifests.items():
            if isinstance(mv, dict):
                manifests_map[str(mb)] = {
                    "gid": str(mv.get("gid") or ""),
                    "download": int(mv.get("download") or 0) if str(mv.get("download") or "").isdigit() else 0,
                    "size": int(mv.get("size") or 0) if str(mv.get("size") or "").isdigit() else 0,
                }
            elif isinstance(mv, (str, int)):
                manifests_map[str(mb)] = {"gid": str(mv), "download": 0, "size": 0}

        if is_shared:
            role = "redist"
            role_label = "Redistribuible común"
        elif dlc_id:
            role = "dlc"
            role_label = f"DLC #{dlc_id}"
        elif lang_val:
            role = "language"
            role_label = f"Idioma · {LANG_ES.get(lang_val, lang_val.title())}"
        elif os_val:
            role = "main"
            role_label = f"Principal ({os_val.upper()})"
        else:
            role = "base"
            role_label = "Datos base / común"

        custom_name = str(dv.get("name") or "").strip()
        depots.append(
            {
                "depot_id": dk,
                "name": custom_name or role_label,
                "os": os_val,
                "arch": arch_val,
                "language": lang_val,
                "language_label": LANG_ES.get(lang_val, lang_val.title()) if lang_val else "",
                "dlc_id": dlc_id,
                "from_app": from_app,
                "is_shared": is_shared,
                "role": role,
                "role_label": role_label,
                "manifests": manifests_map,
                "steamdb_manifests_url": f"https://steamdb.info/depot/{dk}/manifests/",
            }
        )

    depots.sort(
        key=lambda d: (
            1 if d["is_shared"] else 0,
            1 if d["role"] == "dlc" else 0,
            1 if d["role"] == "language" else 0,
            0 if d["language"] in ("spanish", "latam", "") else 1,
            int(d["depot_id"]),
        )
    )

    # Desarrolladores / editores / fecha
    devs = store_data.get("developers") or ([common["developer"]] if common.get("developer") else [])
    pubs = store_data.get("publishers") or ([common["publisher"]] if common.get("publisher") else [])
    release_date = (store_data.get("release_date") or {}).get("date") or ""
    if not release_date and str(common.get("steam_release_date") or "").isdigit():
        release_date = time.strftime("%d/%m/%Y", time.gmtime(int(common["steam_release_date"])))
    short_desc = re.sub(r"<[^>]+>", "", str(store_data.get("short_description") or "")).strip()
    is_free = bool(store_data.get("is_free"))
    coming_soon = bool((store_data.get("release_date") or {}).get("coming_soon"))
    has_purchasable = bool(
        store_data.get("price_overview")
        or store_data.get("packages")
        or store_data.get("package_groups")
    )
    delisted_guess = app_type.lower() in ("game", "application", "dlc") and (
        (not in_store)
        or (not is_free and not coming_soon and not has_purchasable)
    )
    genres = [g.get("description") for g in (store_data.get("genres") or []) if isinstance(g, dict) and g.get("description")][:4]

    encoded_name = urllib.parse.quote(name)
    result = {
        "app_id": app_id,
        "name": name,
        "type": app_type,
        "installdir": installdir,
        "in_store": in_store,
        "delisted_guess": delisted_guess,
        "is_free": is_free,
        "developers": devs[:3],
        "publishers": pubs[:3],
        "release_date": release_date,
        "short_description": short_desc[:320],
        "genres": genres,
        "platforms": platforms,
        "image": f"/api/image/{app_id}",
        "legacy_branch_count": sum(1 for b in branches if not b["is_public"] and not b["pwdrequired"]),
        "branches": branches,
        "depots": depots,
        "links": {
            "steam_store": f"https://store.steampowered.com/app/{app_id}/",
            "steamdb_app": f"https://steamdb.info/app/{app_id}/",
            "steamdb_depots": f"https://steamdb.info/app/{app_id}/depots/",
            "steamdb_patchnotes": f"https://steamdb.info/app/{app_id}/patchnotes/",
            "steam_guides": f"https://steamcommunity.com/app/{app_id}/guides/?searchText=manifest",
            "google_manifests": f"https://www.google.com/search?q=download_depot+{app_id}+manifest",
            "github_manifests": f"https://github.com/search?q=download_depot+{app_id}+OR+%22{app_id}%22+manifest&type=code",
            "speedrun": f"https://www.speedrun.com/search?q={encoded_name}",
            "pcgamingwiki": f"https://www.pcgamingwiki.com/wiki/Special:Search?search={encoded_name}",
            "gog": f"https://www.gog.com/en/games?query={encoded_name}",
            "archive_shareware": f"https://archive.org/details/softwarelibrary_msdos_shareware?query={encoded_name}",
        },
    }
    cache_set(ckey, result, ttl=600)
    return result


def fetch_header_image(app_id: str) -> tuple[bytes, str]:
    ckey = f"img:{app_id}"
    cached = cache_get(ckey)
    if cached:
        return cached
    urls = [
        f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{app_id}/header.jpg",
        f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg",
    ]
    for u in urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=6) as resp:
                if resp.status == 200:
                    ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0]
                    data = resp.read()
                    if len(data) > 500:
                        cache_set(ckey, (data, ctype), ttl=1800)
                        return data, ctype
        except Exception:
            continue
    # Placeholder SVG limpio y elegante
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="460" height="215" viewBox="0 0 460 215">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#132234"/>
      <stop offset="100%" stop-color="#0c1117"/>
    </linearGradient>
  </defs>
  <rect width="460" height="215" fill="url(#g)"/>
  <rect x="16" y="16" width="428" height="183" rx="10" fill="none" stroke="#294058" stroke-width="1.5" stroke-dasharray="6 4"/>
  <text x="230" y="96" text-anchor="middle" fill="#38bdf8" font-family="ui-monospace,Consolas,monospace" font-size="22" font-weight="700">APP {app_id}</text>
  <text x="230" y="126" text-anchor="middle" fill="#8ca3bc" font-family="system-ui,sans-serif" font-size="13">Sin portada en CDN · Metadatos vía Steam PICS</text>
</svg>""".encode("utf-8")
    return svg, "image/svg+xml"


def parse_pasted_input(text: str, current_app: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extrae pares AppID / DepotID / ManifestID de texto o enlaces pegados desde SteamDB."""
    raw = (text or "").strip()
    found: list[dict[str, Any]] = []
    default_app_id = str((current_app or {}).get("app_id") or "")
    default_app_name = str((current_app or {}).get("name") or (f"App {default_app_id}" if default_app_id else ""))
    default_installdir = str((current_app or {}).get("installdir") or default_app_name)

    # 1. Comandos download_depot <app> <depot> [manifest]
    for m in re.finditer(r"download_depot\s+(\d{1,10})\s+(\d{1,10})(?:\s+(\d{5,22}))?", raw, re.IGNORECASE):
        aid, did, mid = m.group(1), m.group(2), m.group(3) or ""
        found.append(
            {
                "app_id": aid,
                "app_name": default_app_name if aid == default_app_id else f"App {aid}",
                "installdir": default_installdir if aid == default_app_id else f"app_{aid}",
                "depot_id": did,
                "manifest_id": mid,
                "branch": "manual",
                "label": f"Depot {did} (importado)",
                "mode": "manifest",
                "download_bytes": 0,
                "size_bytes": 0,
            }
        )

    # 2. Comandos DepotDownloader -app X -depot Y -manifest Z
    if not found and "-app" in raw.lower():
        ma = re.search(r"-app\s+(\d{1,10})", raw, re.IGNORECASE)
        md = re.search(r"-depot\s+([\d\s]+?)(?:\s+-|$)", raw, re.IGNORECASE)
        mm = re.search(r"-manifest\s+([\d\s]+?)(?:\s+-|$)", raw, re.IGNORECASE)
        if ma and md:
            aid = ma.group(1)
            dlist = re.findall(r"\d+", md.group(1))
            mlist = re.findall(r"\d+", mm.group(1)) if mm else []
            for idx, did in enumerate(dlist):
                mid = mlist[idx] if idx < len(mlist) else ""
                found.append(
                    {
                        "app_id": aid,
                        "app_name": default_app_name if aid == default_app_id else f"App {aid}",
                        "installdir": default_installdir if aid == default_app_id else f"app_{aid}",
                        "depot_id": did,
                        "manifest_id": mid,
                        "branch": "manual",
                        "label": f"Depot {did} (importado)",
                        "mode": "manifest",
                        "download_bytes": 0,
                        "size_bytes": 0,
                    }
                )

    # 3. URL de SteamDB /depot/<did>/...
    depot_only = None
    m_dep = re.search(r"steamdb\.info/depot/(\d{1,10})", raw, re.IGNORECASE)
    if m_dep:
        depot_only = m_dep.group(1)

    app_only = None
    m_app = re.search(r"(?:steampowered\.com|steamdb\.info)/app/(\d{1,10})", raw, re.IGNORECASE)
    if m_app:
        app_only = m_app.group(1)

    # 4. Líneas sueltas con 2 o 3 números (app depot manifest)
    if not found and not m_dep and not m_app:
        for line in raw.splitlines():
            nums = re.findall(r"\b\d+\b", line)
            if len(nums) == 3 and len(nums[2]) >= 10:
                aid, did, mid = nums[0], nums[1], nums[2]
                found.append(
                    {
                        "app_id": aid,
                        "app_name": default_app_name if aid == default_app_id else f"App {aid}",
                        "installdir": default_installdir if aid == default_app_id else f"app_{aid}",
                        "depot_id": did,
                        "manifest_id": mid,
                        "branch": "manual",
                        "label": f"Depot {did} (importado)",
                        "mode": "manifest",
                        "download_bytes": 0,
                        "size_bytes": 0,
                    }
                )
            elif len(nums) == 2 and len(nums[1]) >= 12 and default_app_id:
                did, mid = nums[0], nums[1]
                found.append(
                    {
                        "app_id": default_app_id,
                        "app_name": default_app_name,
                        "installdir": default_installdir,
                        "depot_id": did,
                        "manifest_id": mid,
                        "branch": "manual",
                        "label": f"Depot {did} (importado)",
                        "mode": "manifest",
                        "download_bytes": 0,
                        "size_bytes": 0,
                    }
                )

    # 5. Un único ManifestID suelto (14–22 dígitos)
    single_manifest = None
    if not found:
        m_one = re.fullmatch(r"\d{14,22}", raw)
        if m_one:
            single_manifest = m_one.group(0)

    return {
        "items": found,
        "app_id": app_only,
        "depot_id": depot_only,
        "single_manifest": single_manifest,
    }


# ---------------------------------------------------------------------------
# Detección y sincronización de la biblioteca Steam del usuario (100 % oficial)
# ---------------------------------------------------------------------------

def _is_file_readonly(path: Path) -> bool:
    try:
        st = path.stat()
        if platform.system() == "Windows":
            attrs = getattr(st, "st_file_attributes", 0)
            return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_READONLY", 0x1))
        return not bool(st.st_mode & 0o222)
    except OSError:
        return False


def _set_file_readonly(path: Path, lock: bool) -> None:
    sysname = platform.system()
    if sysname == "Windows":
        subprocess.run(["attrib", "+R" if lock else "-R", str(path)], check=True)
    else:
        os.chmod(path, 0o444 if lock else 0o644)
        if sysname == "Darwin":
            subprocess.run(["chflags", "uchg" if lock else "nouchg", str(path)], check=False)


def _discover_steam_roots(extra_dirs: list[str] | None = None) -> list[Path]:
    """Devuelve carpetas raíz de Steam o steamapps existentes en este equipo."""
    sysname = platform.system()
    cands: list[Path] = []
    if extra_dirs:
        for raw in extra_dirs:
            s = str(raw or "").strip().strip('"')
            if s:
                cands.append(Path(s).expanduser())

    if sysname == "Windows":
        try:
            import winreg  # type: ignore[import-not-found]
            for hive, subkey, valname in [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ]:
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        val, _ = winreg.QueryValueEx(k, valname)
                        if val:
                            cands.append(Path(str(val)))
                except OSError:
                    pass
        except ImportError:
            pass
        cands.extend([
            Path(r"C:\Program Files (x86)\Steam"),
            Path(r"C:\Program Files\Steam"),
        ])
        for drv in "CDEFGH":
            cands.append(Path(f"{drv}:\\Steam"))
            cands.append(Path(f"{drv}:\\SteamLibrary"))
            cands.append(Path(f"{drv}:\\Games\\Steam"))
    elif sysname == "Darwin":
        cands.append(Path.home() / "Library" / "Application Support" / "Steam")
    else:
        home = Path.home()
        cands.extend([
            home / ".local" / "share" / "Steam",
            home / ".steam" / "steam",
            home / ".steam" / "root",
            home / ".steam" / "debian-installation",
            home / ".var" / "app" / "com.valvesoftware.Steam" / "data" / "Steam",
            home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            Path("/run/media/mmcblk0p1"),
        ])

    seen: set[str] = set()
    out: list[Path] = []
    for p in cands:
        try:
            if not p.is_dir():
                continue
            rp = str(p.resolve())
            key = rp.lower() if sysname == "Windows" else rp
            if key not in seen:
                seen.add(key)
                out.append(Path(rp))
        except OSError:
            continue
    return out


def _extract_library_paths_from_vdf(text: str) -> list[str]:
    paths: list[str] = []
    for m in re.finditer(r'"path"\s+"([^"]+)"', text, re.I):
        paths.append(m.group(1).replace("\\\\", "\\"))
    for m in re.finditer(r'^\s*"\d+"\s+"([A-Za-z]:\\\\[^"]+|/[^"]+)"', text, re.M):
        paths.append(m.group(1).replace("\\\\", "\\"))
    return paths


def detect_local_steam_libraries(extra_dirs: list[str] | None = None) -> tuple[list[Path], list[Path]]:
    """Devuelve (steamapps_dirs, steam_roots) existentes en el equipo local."""
    sysname = platform.system()
    roots = _discover_steam_roots(extra_dirs)
    seen_sa: set[str] = set()
    steamapps_list: list[Path] = []

    def _add_sa(cand: Path) -> None:
        try:
            if cand.name.lower() != "steamapps" and (cand / "steamapps").is_dir():
                cand = cand / "steamapps"
            if not cand.is_dir():
                return
            rp = str(cand.resolve())
            key = rp.lower() if sysname == "Windows" else rp
            if key not in seen_sa:
                seen_sa.add(key)
                steamapps_list.append(Path(rp))
        except OSError:
            pass

    for r in roots:
        _add_sa(r)
        for vdf_cand in (r / "steamapps" / "libraryfolders.vdf", r / "libraryfolders.vdf", r / "config" / "libraryfolders.vdf"):
            if vdf_cand.is_file():
                try:
                    txt = vdf_cand.read_text(encoding="utf-8", errors="ignore")
                    for lp in _extract_library_paths_from_vdf(txt):
                        _add_sa(Path(lp))
                except OSError:
                    pass

    return steamapps_list, roots


def _parse_acf_quick(text: str) -> dict[str, Any] | None:
    def _val(key: str) -> str:
        m = re.search(rf'"{re.escape(key)}"\s+"([^"]*)"', text, re.I)
        return m.group(1).strip() if m else ""

    aid = _val("appid")
    if not aid.isdigit():
        return None
    try:
        size_b = int(_val("SizeOnDisk") or _val("BytesDownloaded") or "0")
    except ValueError:
        size_b = 0
    try:
        last_p = int(_val("LastPlayed") or _val("LastUpdated") or "0")
    except ValueError:
        last_p = 0
    return {
        "app_id": aid,
        "name": _val("name")[:180],
        "installdir": _val("installdir")[:180],
        "build_id": _val("buildid")[:32],
        "size_bytes": max(0, size_b),
        "last_played": max(0, last_p),
        "installed": 1,
    }


def _extract_apps_from_libraryfolders_vdf(text: str) -> list[dict[str, Any]]:
    found: dict[str, int] = {}
    for m in re.finditer(r'"apps"\s*\{([^{}]*)\}', text, re.I | re.S):
        for kv in re.finditer(r'"(\d{1,10})"\s+"(\d*)"', m.group(1)):
            aid = kv.group(1)
            sz = int(kv.group(2)) if kv.group(2).isdigit() else 0
            found[aid] = max(found.get(aid, 0), sz)
    return [{"app_id": aid, "size_bytes": sz, "installed": 1} for aid, sz in found.items()]


def _extract_apps_from_localconfig_vdf(text: str) -> list[dict[str, Any]]:
    """Lee SOLO el bloque 'apps' (IDs numéricos + LastPlayed/Playtime) de localconfig.vdf."""
    idx_map = get_steam_index_map()
    cat = load_static_catalog()
    out: dict[str, dict[str, Any]] = {}
    # Buscar bloques "apps" { ... } de Valve\Steam\apps (ignorando credenciales/tokens)
    for m in re.finditer(r'"apps"\s*\{', text, re.I):
        start = m.end()
        depth = 1
        pos = start
        n = len(text)
        # Escaneo rápido por llave respetando comillas
        in_q = False
        esc = False
        while pos < n and depth > 0:
            ch = text[pos]
            if esc:
                esc = False
            elif ch == "\\" and in_q:
                esc = True
            elif ch == '"':
                in_q = not in_q
            elif not in_q:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
            pos += 1
        if depth != 0:
            continue
        block = text[start : pos - 1]
        for am in re.finditer(r'"(\d{1,10})"\s*\{', block):
            aid = am.group(1)
            if aid not in idx_map and aid not in cat:
                continue
            sub_start = am.end()
            sub_chunk = block[sub_start : sub_start + 500]
            lp_m = re.search(r'"LastPlayed"\s+"(\d+)"', sub_chunk, re.I)
            pt_m = re.search(r'"Playtime"\s+"(\d+)"', sub_chunk, re.I)
            lp = int(lp_m.group(1)) if lp_m else 0
            pt = int(pt_m.group(1)) if pt_m else 0
            prev = out.get(aid)
            if not prev or lp > prev["last_played"] or pt > prev["playtime_min"]:
                out[aid] = {
                    "app_id": aid,
                    "name": idx_map.get(aid, f"App {aid}"),
                    "installed": 0,
                    "last_played": lp,
                    "playtime_min": pt,
                }
    return list(out.values())


def parse_uploaded_library_text(filename: str, content: str) -> list[dict[str, Any]]:
    """Interpreta appmanifest_*.acf, libraryfolders.vdf, localconfig.vdf, JSON, XML o texto con AppIDs."""
    fname = (filename or "").lower()
    txt = (content or "").strip()
    if not txt:
        return []
    idx_map = get_steam_index_map()
    cat = load_static_catalog()

    # 1) appmanifest_*.acf
    if '"appstate"' in txt[:200].lower() or fname.endswith(".acf"):
        one = _parse_acf_quick(txt)
        return [one] if one else []

    # 2) libraryfolders.vdf
    if '"libraryfolders"' in txt[:200].lower() or "libraryfolders" in fname:
        return _extract_apps_from_libraryfolders_vdf(txt)

    # 3) localconfig.vdf
    if "localconfig" in fname or '"userlocalconfigstore"' in txt[:250].lower():
        return _extract_apps_from_localconfig_vdf(txt)

    # 4) JSON (GetOwnedGames o lista de juegos)
    if txt.startswith("{") or txt.startswith("["):
        try:
            data = json.loads(txt)
            arr = (
                data.get("response", {}).get("games")
                if isinstance(data, dict) and isinstance(data.get("response"), dict)
                else (data.get("games") if isinstance(data, dict) else data)
            )
            if isinstance(arr, list):
                res: list[dict[str, Any]] = []
                for it in arr:
                    if isinstance(it, (int, str)) and str(it).isdigit():
                        aid = str(it)
                        res.append({"app_id": aid, "name": idx_map.get(aid, f"App {aid}")})
                    elif isinstance(it, dict):
                        aid = str(it.get("appid") or it.get("app_id") or it.get("id") or "").strip()
                        if aid.isdigit():
                            res.append({
                                "app_id": aid,
                                "name": str(it.get("name") or idx_map.get(aid) or f"App {aid}")[:180],
                                "playtime_min": int(it.get("playtime_forever") or it.get("playtime_min") or 0),
                                "last_played": int(it.get("rtime_last_played") or it.get("last_played") or 0),
                                "installed": 1 if it.get("installed") else 0,
                                "size_bytes": int(it.get("size_bytes") or 0),
                            })
                if res:
                    return res
        except Exception:
            pass

    # 5) XML (Steam gamesList export)
    if txt.startswith("<") and ("<gameslist" in txt[:400].lower() or "<game>" in txt[:800].lower()):
        try:
            root = ET.fromstring(txt)
            res = []
            for g in root.findall(".//game"):
                aid = (g.findtext("appID") or g.findtext("appid") or "").strip()
                if not aid.isdigit():
                    continue
                nm = (g.findtext("name") or idx_map.get(aid) or f"App {aid}").strip()[:180]
                hrs_s = (g.findtext("hoursOnRecord") or "0").replace(",", "").strip()
                try:
                    pt = int(round(float(hrs_s) * 60))
                except ValueError:
                    pt = 0
                res.append({"app_id": aid, "name": nm, "playtime_min": max(0, pt)})
            if res:
                return res
        except Exception:
            pass

    # 6) Fallback: CSV / texto con AppIDs o URLs store.steampowered.com/app/<id>
    seen: set[str] = set()
    res = []
    for m in re.finditer(r"(?:store\.steampowered\.com/app/|steamdb\.info/app/|\b)(\d{2,9})\b", txt):
        aid = m.group(1)
        if aid in seen:
            continue
        if aid in idx_map or aid in cat:
            seen.add(aid)
            res.append({"app_id": aid, "name": idx_map.get(aid, f"App {aid}")})
    return res


def upsert_owned_games(games: list[dict[str, Any]], default_source: str = "manual", replace: bool = False) -> int:
    idx_map = get_steam_index_map()
    beta_meta = load_beta_codes_data().get("games_meta") or {}
    now = int(time.time())
    cleaned: list[tuple[Any, ...]] = []
    seen_ids: set[str] = set()
    for raw in games:
        aid = str(raw.get("app_id") or raw.get("appid") or "").strip()
        if not aid.isdigit() or len(aid) > 10 or aid in seen_ids:
            continue
        seen_ids.add(aid)
        meta_nm = (beta_meta.get(aid) or {}).get("name") or ""
        nm = str(raw.get("name") or "").strip()
        if not nm or nm == f"App {aid}":
            nm = idx_map.get(aid) or meta_nm or f"App {aid}"
        nm = nm[:180]
        src = str(raw.get("source") or default_source)[:24]
        inst = 1 if raw.get("installed") else 0
        build_id = str(raw.get("build_id") or "")[:32]
        try:
            size_b = max(0, int(raw.get("size_bytes") or 0))
        except (TypeError, ValueError):
            size_b = 0
        try:
            pt = max(0, int(raw.get("playtime_min") or 0))
        except (TypeError, ValueError):
            pt = 0
        try:
            lp = max(0, int(raw.get("last_played") or 0))
        except (TypeError, ValueError):
            lp = 0
        acf_path = str(raw.get("acf_path") or "")[:500]
        acf_locked = 1 if raw.get("acf_locked") else 0
        installdir = str(raw.get("installdir") or "")[:180]
        lib_path = str(raw.get("library_path") or "")[:400]
        cleaned.append((aid, nm, src, inst, build_id, size_b, pt, lp, acf_path, acf_locked, installdir, lib_path, now))

    with _db_lock:
        conn = get_db()
        try:
            if replace:
                conn.execute("DELETE FROM owned_games")
            for row in cleaned:
                aid, nm, src, inst, build_id, size_b, pt, lp, acf_path, acf_locked, installdir, lib_path, ts = row
                conn.execute(
                    """
                    INSERT INTO owned_games
                        (app_id, name, source, installed, build_id, size_bytes, playtime_min, last_played,
                         acf_path, acf_locked, installdir, library_path, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(app_id) DO UPDATE SET
                        name = CASE WHEN excluded.name != ('App ' || excluded.app_id) AND excluded.name != '' THEN excluded.name ELSE owned_games.name END,
                        source = CASE WHEN excluded.installed = 1 THEN excluded.source WHEN owned_games.source = 'local_acf' THEN owned_games.source ELSE excluded.source END,
                        installed = MAX(owned_games.installed, excluded.installed),
                        build_id = CASE WHEN excluded.build_id != '' THEN excluded.build_id ELSE owned_games.build_id END,
                        size_bytes = CASE WHEN excluded.size_bytes > 0 THEN excluded.size_bytes ELSE owned_games.size_bytes END,
                        playtime_min = MAX(owned_games.playtime_min, excluded.playtime_min),
                        last_played = MAX(owned_games.last_played, excluded.last_played),
                        acf_path = CASE WHEN excluded.acf_path != '' THEN excluded.acf_path ELSE owned_games.acf_path END,
                        acf_locked = CASE WHEN excluded.acf_path != '' THEN excluded.acf_locked ELSE owned_games.acf_locked END,
                        installdir = CASE WHEN excluded.installdir != '' THEN excluded.installdir ELSE owned_games.installdir END,
                        library_path = CASE WHEN excluded.library_path != '' THEN excluded.library_path ELSE owned_games.library_path END,
                        updated_at = excluded.updated_at
                    """,
                    row,
                )
            conn.commit()
        finally:
            conn.close()
    return len(cleaned)


def scan_local_steam(extra_dirs: list[str] | None = None, include_localconfig: bool = True) -> dict[str, Any]:
    steamapps_dirs, roots = detect_local_steam_libraries(extra_dirs)
    installed_map: dict[str, dict[str, Any]] = {}
    history_map: dict[str, dict[str, Any]] = {}
    idx_map = get_steam_index_map()

    for sa in steamapps_dirs:
        for acf in sorted(sa.glob("appmanifest_*.acf")):
            try:
                txt = acf.read_text(encoding="utf-8", errors="ignore")
                parsed = _parse_acf_quick(txt)
                if not parsed:
                    continue
                aid = parsed["app_id"]
                if aid == "228980":
                    continue  # Steamworks Common Redistributables
                parsed["source"] = "local_acf"
                parsed["acf_path"] = str(acf)
                parsed["acf_locked"] = 1 if _is_file_readonly(acf) else 0
                parsed["library_path"] = str(sa)
                if not parsed["name"]:
                    parsed["name"] = idx_map.get(aid, f"App {aid}")
                installed_map[aid] = parsed
            except OSError:
                continue

        vdf = sa / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                for it in _extract_apps_from_libraryfolders_vdf(vdf.read_text(encoding="utf-8", errors="ignore")):
                    aid = it["app_id"]
                    if aid == "228980" or aid in installed_map:
                        continue
                    if aid in idx_map:
                        it["name"] = idx_map[aid]
                        it["source"] = "local_vdf"
                        it["library_path"] = str(sa)
                        installed_map[aid] = it
            except OSError:
                pass

    if include_localconfig:
        for r in roots:
            ud = r / "userdata"
            if not ud.is_dir():
                continue
            for lc in ud.glob("*/config/localconfig.vdf"):
                try:
                    raw = lc.read_text(encoding="utf-8", errors="ignore")
                    for it in _extract_apps_from_localconfig_vdf(raw):
                        aid = it["app_id"]
                        if aid in installed_map:
                            installed_map[aid]["playtime_min"] = max(installed_map[aid].get("playtime_min", 0), it.get("playtime_min", 0))
                            installed_map[aid]["last_played"] = max(installed_map[aid].get("last_played", 0), it.get("last_played", 0))
                        elif aid not in history_map:
                            it["source"] = "local_history"
                            history_map[aid] = it
                except OSError:
                    continue

    # Marcar como no instalados los que antes tenían acf_path y ya no existen en disco
    combined = list(installed_map.values()) + list(history_map.values())
    if steamapps_dirs:
        with _db_lock:
            conn = get_db()
            try:
                for row in conn.execute("SELECT app_id, acf_path FROM owned_games WHERE installed = 1 AND acf_path != ''").fetchall():
                    if row["app_id"] not in installed_map and not Path(row["acf_path"]).is_file():
                        conn.execute("UPDATE owned_games SET installed = 0, acf_path = '', acf_locked = 0 WHERE app_id = ?", (row["app_id"],))
                conn.commit()
            finally:
                conn.close()

    saved_count = upsert_owned_games(combined, default_source="local_acf", replace=False)
    return {
        "libraries_scanned": [str(p) for p in steamapps_dirs],
        "roots_scanned": [str(p) for p in roots],
        "found_installed": len(installed_map),
        "found_history": len(history_map),
        "saved": saved_count,
    }


def resolve_steam_profile_to_id64(profile_input: str, api_key: str) -> tuple[str, str]:
    """Convierte URL de perfil Steam, vanity o SteamID64 en (steamid64, persona_o_vanity)."""
    raw = (profile_input or "").strip()
    if not raw:
        raise ValueError("Introduce tu SteamID64, nombre personalizado o URL de perfil de Steam.")
    m_prof = re.search(r"steamcommunity\.com/profiles/(7656\d{13})", raw, re.I)
    if m_prof:
        return m_prof.group(1), m_prof.group(1)
    if re.fullmatch(r"7656\d{13}", raw):
        return raw, raw
    m_van = re.search(r"steamcommunity\.com/id/([^/?#]+)", raw, re.I)
    vanity = m_van.group(1) if m_van else re.sub(r"[^A-Za-z0-9_.\-]", "", raw)
    if not vanity:
        raise ValueError("Formato de perfil no reconocido. Usa un SteamID64 (7656...) o URL /id/tu_nombre.")

    # 1) Oficial ISteamUser/ResolveVanityURL/v1/
    q = urllib.parse.urlencode({"key": api_key, "vanityurl": vanity})
    url = f"https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/?{q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as r:
            d = json.loads(r.read().decode("utf-8", errors="replace")).get("response") or {}
        if d.get("success") == 1 and d.get("steamid"):
            return str(d["steamid"]), vanity
        if d.get("success") == 42:
            raise ValueError(f"No se encontró ningún perfil público de Steam con el nombre «{vanity}».")
    except urllib.error.HTTPError as he:
        if he.code in (401, 403):
            raise ValueError("La Steam Web API Key no es válida o fue revocada (HTTP 401/403). Obtén una gratis en steamcommunity.com/dev/apikey.") from he
    except ValueError:
        raise
    except Exception:
        pass

    # 2) Fallback XML público (solo resuelve vanity -> steamID64)
    xurl = f"https://steamcommunity.com/id/{urllib.parse.quote(vanity)}/?xml=1"
    try:
        req = urllib.request.Request(xurl, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            x = r.read(4096).decode("utf-8", errors="replace")
        mid = re.search(r"<steamID64>(7656\d{13})</steamID64>", x)
        mnm = re.search(r"<steamID><!\[CDATA\[(.*?)\]\]></steamID>", x)
        if mid:
            return mid.group(1), (mnm.group(1).strip() if mnm else vanity)
    except Exception:
        pass
    raise ValueError(f"No se pudo resolver el perfil «{vanity}». Prueba pegando tu SteamID64 (17 dígitos empezando por 7656).")


def sync_steam_web_api_library(profile_input: str, api_key: str) -> dict[str, Any]:
    """Importa todos los juegos comprados usando la API oficial de Valve (nunca guarda api_key)."""
    key = (api_key or "").strip()
    if not re.fullmatch(r"[A-Fa-f0-9]{20,64}", key):
        raise ValueError("Introduce una Steam Web API Key válida (32 caracteres hexadecimales). Puedes generarla gratis en https://steamcommunity.com/dev/apikey (no es tu contraseña).")
    steamid64, label = resolve_steam_profile_to_id64(profile_input, key)
    params = urllib.parse.urlencode({
        "key": key,
        "steamid": steamid64,
        "include_appinfo": "1",
        "include_played_free_games": "1",
        "format": "json",
    })
    url = f"https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            payload = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as he:
        if he.code in (401, 403):
            raise ValueError("La Steam Web API Key fue rechazada por Valve (401/403). Comprueba que la copiaste completa.") from he
        raise ValueError(f"Valve devolvió HTTP {he.code} al consultar tu biblioteca.") from he
    except Exception as exc:
        raise ValueError(f"No se pudo conectar con api.steampowered.com: {exc}") from exc

    resp = payload.get("response") or {}
    games_raw = resp.get("games")
    if not games_raw:
        raise ValueError(
            "Steam devolvió una lista vacía. Asegúrate de poner «Detalles de los juegos» en Público en "
            "https://steamcommunity.com/my/edit/settings (y desmarcar «Mantener tiempo de juego privado» si quieres ver horas)."
        )

    rows = [
        {
            "app_id": str(g.get("appid")),
            "name": str(g.get("name") or f"App {g.get('appid')}")[:180],
            "source": "steam_api",
            "installed": 0,
            "playtime_min": int(g.get("playtime_forever") or 0),
            "last_played": int(g.get("rtime_last_played") or 0),
        }
        for g in games_raw
        if str(g.get("appid") or "").isdigit()
    ]
    saved = upsert_owned_games(rows, default_source="steam_api", replace=False)
    return {
        "steamid64": steamid64,
        "profile_label": label,
        "imported": saved,
        "reported_count": int(resp.get("game_count") or saved),
    }


def get_library_payload() -> dict[str, Any]:
    cat = load_static_catalog()
    beta_data = load_beta_codes_data()
    beta_meta = beta_data.get("games_meta") or {}
    active_code_ids = {
        str(c.get("app_id"))
        for c in (beta_data.get("official_beta_codes") or [])
        if c.get("status") == "active"
    }
    idx_map = get_steam_index_map()

    with _db_lock:
        conn = get_db()
        try:
            db_rows = conn.execute("SELECT * FROM owned_games ORDER BY installed DESC, playtime_min DESC, name COLLATE NOCASE ASC").fetchall()
            custom_counts: dict[str, int] = {}
            for cr in conn.execute("SELECT app_id, COUNT(*) AS c FROM custom_versions GROUP BY app_id").fetchall():
                custom_counts[str(cr["app_id"])] = int(cr["c"])
        finally:
            conn.close()

    games: list[dict[str, Any]] = []
    n_installed = 0
    n_with_ver = 0
    n_steamdb = 0
    n_codes = 0
    n_locked = 0
    tot_size = 0
    tot_play = 0

    for r in db_rows:
        aid = str(r["app_id"])
        cat_vers = cat.get(aid) or []
        cust_c = custom_counts.get(aid, 0)
        ver_count = len(cat_vers) + cust_c
        has_steamdb = any("pics" not in str(v.get("source", "")).lower() for v in cat_vers)
        has_pics = any("pics" in str(v.get("source", "")).lower() for v in cat_vers)
        has_code = aid in active_code_ids
        acf_p = str(r["acf_path"] or "")
        acf_exists = bool(acf_p and Path(acf_p).is_file())
        acf_locked = _is_file_readonly(Path(acf_p)) if acf_exists else bool(r["acf_locked"])
        inst = bool(r["installed"])
        sz = int(r["size_bytes"] or 0)
        pt = int(r["playtime_min"] or 0)

        if inst:
            n_installed += 1
        if ver_count > 0:
            n_with_ver += 1
        if has_steamdb:
            n_steamdb += 1
        if has_code:
            n_codes += 1
        if acf_locked:
            n_locked += 1
        tot_size += sz
        tot_play += pt

        meta = beta_meta.get(aid) or {}
        display_name = str(r["name"] or "").strip()
        if not display_name or display_name == f"App {aid}":
            display_name = idx_map.get(aid) or meta.get("name") or f"App {aid}"

        games.append({
            "app_id": aid,
            "name": display_name,
            "source": str(r["source"] or "local"),
            "installed": inst,
            "build_id": str(r["build_id"] or ""),
            "size_bytes": sz,
            "playtime_min": pt,
            "last_played": int(r["last_played"] or 0),
            "acf_path": acf_p if acf_exists else "",
            "can_toggle_acf": acf_exists,
            "acf_locked": acf_locked,
            "installdir": str(r["installdir"] or ""),
            "library_path": str(r["library_path"] or ""),
            "version_count": ver_count,
            "custom_count": cust_c,
            "has_steamdb": has_steamdb,
            "has_pics": has_pics,
            "has_active_code": has_code,
            "preview_versions": [str(v.get("version") or "") for v in cat_vers[:4]],
            "genre": str(meta.get("genre") or ""),
            "image": f"/api/image/{aid}",
        })

    sa_dirs, _ = detect_local_steam_libraries()
    return {
        "games": games,
        "stats": {
            "total": len(games),
            "installed": n_installed,
            "with_versions": n_with_ver,
            "with_steamdb": n_steamdb,
            "with_codes": n_codes,
            "locked_acf": n_locked,
            "total_size_bytes": tot_size,
            "total_playtime_min": tot_play,
        },
        "env": {
            "os": platform.system(),
            "detected_steam_dirs": [str(p) for p in sa_dirs],
            "has_local_steam": len(sa_dirs) > 0,
        },
    }


def build_desktop_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        files = [
            ("retrodepot_desktop.py", 0o755),
            ("Ejecutar_Windows.bat", 0o644),
            ("ejecutar_linux_mac.sh", 0o755),
            ("README.md", 0o644),
        ]
        for fname, mode in files:
            p = DESKTOP_DIR / fname
            if not p.is_file():
                continue
            info = zipfile.ZipInfo(f"RetroDepot-Desktop/{fname}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (mode & 0xFFFF) << 16
            info.date_time = time.localtime(p.stat().st_mtime)[:6]
            zf.writestr(info, p.read_bytes())
        if CATALOG_PATH.is_file():
            info = zipfile.ZipInfo("RetroDepot-Desktop/manifests_catalog.json")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            info.date_time = time.localtime(CATALOG_PATH.stat().st_mtime)[:6]
            zf.writestr(info, CATALOG_PATH.read_bytes())
        if BETA_CODES_PATH.is_file():
            info = zipfile.ZipInfo("RetroDepot-Desktop/beta_codes_catalog.json")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            info.date_time = time.localtime(BETA_CODES_PATH.stat().st_mtime)[:6]
            zf.writestr(info, BETA_CODES_PATH.read_bytes())
        if STEAM_INDEX_PATH.is_file():
            info = zipfile.ZipInfo("RetroDepot-Desktop/steam_games_index.tsv.gz")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            info.date_time = time.localtime(STEAM_INDEX_PATH.stat().st_mtime)[:6]
            zf.writestr(info, STEAM_INDEX_PATH.read_bytes())
        acc_bat = BASE_DIR / "Configurar_Cuenta_Steam.bat"
        if acc_bat.is_file():
            info = zipfile.ZipInfo("RetroDepot-Desktop/Configurar_Cuenta_Steam.bat")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            info.date_time = time.localtime(acc_bat.stat().st_mtime)[:6]
            zf.writestr(info, acc_bat.read_bytes())
    return buf.getvalue()


def build_full_zip() -> bytes:
    """Empaqueta la suite completa: App de Escritorio + App Web local + lanzadores."""
    buf = io.BytesIO()
    manifest_files = [
        (BASE_DIR / "README.md", "RetroDepot/README.md", 0o644),
        (BASE_DIR / "server.py", "RetroDepot/server.py", 0o755),
        (BASE_DIR / "script_gen.py", "RetroDepot/script_gen.py", 0o644),
        (BASE_DIR / "manifests_catalog.json", "RetroDepot/manifests_catalog.json", 0o644),
        (BASE_DIR / "beta_codes_catalog.json", "RetroDepot/beta_codes_catalog.json", 0o644),
        (BASE_DIR / "steam_games_index.tsv.gz", "RetroDepot/steam_games_index.tsv.gz", 0o644),
        (BASE_DIR / "Iniciar_Web_Windows.bat", "RetroDepot/Iniciar_Web_Windows.bat", 0o644),
        (BASE_DIR / "Configurar_Cuenta_Steam.bat", "RetroDepot/Configurar_Cuenta_Steam.bat", 0o644),
        (BASE_DIR / "iniciar_web_linux_mac.sh", "RetroDepot/iniciar_web_linux_mac.sh", 0o755),
        (PUBLIC_DIR / "index.html", "RetroDepot/public/index.html", 0o644),
        (PUBLIC_DIR / "styles.css", "RetroDepot/public/styles.css", 0o644),
        (PUBLIC_DIR / "app.js", "RetroDepot/public/app.js", 0o644),
        (DESKTOP_DIR / "retrodepot_desktop.py", "RetroDepot/desktop/retrodepot_desktop.py", 0o755),
        (DESKTOP_DIR / "Ejecutar_Windows.bat", "RetroDepot/desktop/Ejecutar_Windows.bat", 0o644),
        (DESKTOP_DIR / "ejecutar_linux_mac.sh", "RetroDepot/desktop/ejecutar_linux_mac.sh", 0o755),
        (DESKTOP_DIR / "README.md", "RetroDepot/desktop/README.md", 0o644),
    ]
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arcname, mode in manifest_files:
            if not src.is_file():
                continue
            info = zipfile.ZipInfo(arcname)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (mode & 0xFFFF) << 16
            info.date_time = time.localtime(src.stat().st_mtime)[:6]
            zf.writestr(info, src.read_bytes())
    return buf.getvalue()


# ---------------- HANDLER HTTP ----------------
class RetroDepotHandler(BaseHTTPRequestHandler):
    server_version = "RetroDepot/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stdout.write(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} - {fmt % args}\n")
        sys.stdout.flush()

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        filename: str | None = None,
        cache_control: str = "no-cache",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        if filename:
            safe_name = re.sub(r'[^A-Za-z0-9._\-]', "_", filename)
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise ValueError("El cuerpo de la petición supera el límite de 2 MB.")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/api/health":
                dd = cache_get("dd_latest") or FALLBACK_DD_RELEASE
                return self._send_json({"ok": True, "dd_tag": dd["tag_name"], "time": int(time.time())})

            if path == "/api/search":
                q = (qs.get("q") or [""])[0]
                return self._send_json(search_steam_games(q))

            if path == "/api/catalog":
                return self._send_json(build_catalog_summary())

            if path == "/api/directory":
                q = (qs.get("q") or [""])[0]
                page_s = (qs.get("page") or ["1"])[0]
                per_s = (qs.get("per_page") or ["48"])[0]
                letter = (qs.get("letter") or [""])[0]
                sort = (qs.get("sort") or ["verified"])[0]
                return self._send_json(
                    query_steam_directory(
                        q=q,
                        page=int(page_s) if page_s.isdigit() else 1,
                        per_page=int(per_s) if per_s.isdigit() else 48,
                        letter=letter,
                        sort=sort,
                    )
                )

            m_app = re.fullmatch(r"/api/app/(\d{1,10})", path)
            if m_app:
                try:
                    aid = m_app.group(1)
                    data = dict(fetch_app_details(aid))
                    data["historical_versions"] = get_historical_versions(aid)
                    data["official_beta_codes"] = get_official_beta_codes(aid)
                    return self._send_json(data)
                except KeyError as exc:
                    return self._send_json({"error": str(exc)}, status=404)
                except Exception as exc:
                    return self._send_json({"error": f"No se pudo consultar el AppID {m_app.group(1)}: {exc}"}, status=502)

            m_img = re.fullmatch(r"/api/image/(\d{1,10})", path)
            if m_img:
                data, ctype = fetch_header_image(m_img.group(1))
                return self._send_bytes(data, ctype, cache_control="public, max-age=1800")

            if path == "/api/depotdownloader/latest":
                return self._send_json(fetch_latest_dd())

            if path == "/api/profiles":
                with _db_lock:
                    conn = get_db()
                    try:
                        rows = conn.execute("SELECT * FROM profiles ORDER BY updated_at DESC, id DESC").fetchall()
                        return self._send_json({"profiles": [row_to_profile(r) for r in rows]})
                    finally:
                        conn.close()

            if path == "/api/library":
                return self._send_json(get_library_payload())

            if path == "/api/download/desktop":
                p = DESKTOP_DIR / "retrodepot_desktop.py"
                if not p.is_file():
                    return self._send_json({"error": "Archivo no encontrado"}, status=404)
                return self._send_bytes(p.read_bytes(), "text/x-python; charset=utf-8", filename="retrodepot_desktop.py")

            if path == "/api/download/desktop-bundle":
                zbytes = build_desktop_zip()
                return self._send_bytes(zbytes, "application/zip", filename="RetroDepot-Desktop.zip")

            if path == "/api/download/full-bundle":
                zbytes = build_full_zip()
                return self._send_bytes(zbytes, "application/zip", filename="RetroDepot-Completo.zip")

            if path == "/api/download/account-setup-bat":
                dd = cache_get("dd_latest") or FALLBACK_DD_RELEASE
                win_dir = (qs.get("dir") or [r"C:\Games\RetroDepot"])[0]
                bat_txt = generate_account_setup_bat(win_dir, dd_tag=dd["tag_name"])
                return self._send_bytes(bat_txt.encode("ascii", errors="replace"), "text/plain; charset=ascii", filename="Configurar_Cuenta_Steam.bat")

            # Archivos estáticos
            if path == "/" or path == "":
                rel = "index.html"
            else:
                rel = path.lstrip("/")
            candidate = (PUBLIC_DIR / rel).resolve()
            if not str(candidate).startswith(str(PUBLIC_DIR.resolve())) or not candidate.is_file():
                # Fallback SPA solo para rutas sin extensión fuera de /api/
                if not path.startswith("/api/") and "." not in Path(path).name:
                    candidate = PUBLIC_DIR / "index.html"
                else:
                    return self._send_json({"error": "Recurso no encontrado"}, status=404)
            ctype, _ = mimetypes.guess_type(str(candidate))
            if not ctype:
                ctype = "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            return self._send_bytes(candidate.read_bytes(), ctype, cache_control="no-cache")
        except Exception as exc:
            return self._send_json({"error": f"Error interno: {exc}"}, status=500)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
        except Exception as exc:
            return self._send_json({"error": f"JSON inválido: {exc}"}, status=400)

        try:
            if path == "/api/generate":
                dd = cache_get("dd_latest") or FALLBACK_DD_RELEASE
                res = generate_all_scripts(body.get("items") or [], body.get("options") or {}, dd_tag=dd["tag_name"])
                return self._send_json(res)

            if path == "/api/download-script":
                dd = cache_get("dd_latest") or FALLBACK_DD_RELEASE
                fmt = str(body.get("format") or "ps1").lower()
                res = generate_all_scripts(body.get("items") or [], body.get("options") or {}, dd_tag=dd["tag_name"])
                if res.get("empty"):
                    return self._send_json({"error": "La cola está vacía"}, status=400)
                fmap = {
                    "bat": (res["bat"], "retrodepot_descarga.bat", "text/plain; charset=utf-8"),
                    "ps1": (res["ps1"], "retrodepot_descarga.ps1", "text/plain; charset=utf-8"),
                    "sh": (res["sh"], "retrodepot_descarga.sh", "text/x-shellscript; charset=utf-8"),
                    "undo_bat": (res["undo_bat"], "retrodepot_desbloquear_acf.bat", "text/plain; charset=utf-8"),
                    "undo_sh": (res["undo_sh"], "retrodepot_desbloquear_acf.sh", "text/x-shellscript; charset=utf-8"),
                    "filelist": (res["filelist"], "retrodepot_filelist.txt", "text/plain; charset=utf-8"),
                    "console": (res["steam_console"]["text"] + "\n", "steam_console_commands.txt", "text/plain; charset=utf-8"),
                }
                if fmt not in fmap:
                    return self._send_json({"error": "Formato no soportado"}, status=400)
                content, default_name, ctype = fmap[fmt]
                custom_name = str(body.get("filename") or default_name).strip() or default_name
                enc = "utf-8-sig" if fmt == "ps1" else "utf-8"
                return self._send_bytes(content.encode(enc), ctype, filename=custom_name)

            if path == "/api/parse-paste":
                return self._send_json(parse_pasted_input(str(body.get("text") or ""), body.get("current_app")))

            if path == "/api/acf/parse":
                return self._send_json(parse_vdf_acf(str(body.get("content") or "")))

            if path == "/api/library/scan-local":
                raw_dirs = body.get("steam_dirs") or []
                if isinstance(raw_dirs, str):
                    raw_dirs = [d.strip() for d in raw_dirs.splitlines() if d.strip()]
                include_lc = bool(body.get("include_localconfig", True))
                scan_info = scan_local_steam(raw_dirs, include_localconfig=include_lc)
                payload = get_library_payload()
                payload["scan"] = scan_info
                return self._send_json(payload)

            if path == "/api/library/import":
                src = str(body.get("source") or "vdf_upload")[:24]
                replace = bool(body.get("replace", False))
                incoming: list[dict[str, Any]] = []
                if isinstance(body.get("games"), list):
                    for g in body["games"]:
                        if isinstance(g, dict):
                            clean_g = dict(g)
                            # Nunca aceptar rutas de disco arbitrarias desde el cliente
                            clean_g.pop("acf_path", None)
                            clean_g.pop("acf_locked", None)
                            clean_g.pop("library_path", None)
                            if clean_g.get("source") == "local_acf":
                                clean_g["source"] = src
                            incoming.append(clean_g)
                if isinstance(body.get("files"), list):
                    for fitem in body["files"][:400]:
                        if isinstance(fitem, dict):
                            incoming.extend(parse_uploaded_library_text(str(fitem.get("name") or ""), str(fitem.get("content") or "")))
                if body.get("text"):
                    incoming.extend(parse_uploaded_library_text(str(body.get("filename") or "lista.txt"), str(body.get("text") or "")))
                if not incoming:
                    return self._send_json({"error": "No se detectó ningún AppID/juego válido en los datos enviados."}, status=400)
                cnt = upsert_owned_games(incoming, default_source=src, replace=replace)
                payload = get_library_payload()
                payload["imported"] = cnt
                return self._send_json(payload)

            if path == "/api/library/import-steam-api":
                try:
                    info = sync_steam_web_api_library(str(body.get("profile") or ""), str(body.get("api_key") or ""))
                except ValueError as ve:
                    return self._send_json({"error": str(ve)}, status=400)
                payload = get_library_payload()
                payload["sync"] = info
                return self._send_json(payload)

            if path == "/api/library/toggle-acf-lock":
                aid = str(body.get("app_id") or "").strip()
                if not re.fullmatch(r"\d{1,10}", aid):
                    return self._send_json({"error": "AppID inválido"}, status=400)
                with _db_lock:
                    conn = get_db()
                    try:
                        row = conn.execute("SELECT acf_path FROM owned_games WHERE app_id = ?", (aid,)).fetchone()
                    finally:
                        conn.close()
                if not row or not row["acf_path"]:
                    return self._send_json({"error": "Este juego no tiene un archivo appmanifest_*.acf local detectado."}, status=404)
                acf_file = Path(row["acf_path"]).resolve()
                if acf_file.name.lower() != f"appmanifest_{aid}.acf" or not acf_file.is_file():
                    return self._send_json({"error": "Archivo appmanifest_*.acf no encontrado o ruta no válida."}, status=404)
                desired = body.get("lock")
                new_lock = (not _is_file_readonly(acf_file)) if desired is None else bool(desired)
                try:
                    _set_file_readonly(acf_file, new_lock)
                except Exception as exc:
                    return self._send_json({"error": f"No se pudo cambiar el atributo de solo lectura: {exc}"}, status=500)
                actual = _is_file_readonly(acf_file)
                with _db_lock:
                    conn = get_db()
                    try:
                        conn.execute("UPDATE owned_games SET acf_locked = ? WHERE app_id = ?", (1 if actual else 0, aid))
                        conn.commit()
                    finally:
                        conn.close()
                return self._send_json({"app_id": aid, "acf_locked": actual})

            m_bulk_ver = re.fullmatch(r"/api/app/(\d{1,10})/versions/bulk", path)
            if m_bulk_ver:
                aid = m_bulk_ver.group(1)
                raw_text = str(body.get("text") or "")
                def_depot = str(body.get("default_depot_id") or "")
                def_os = str(body.get("os") or "windows").strip().lower()[:20]
                parsed_rows = parse_bulk_versions(raw_text, aid, def_depot, def_os)
                if not parsed_rows:
                    return self._send_json(
                        {"error": "No se detectaron versiones válidas. Pega líneas con 'download_depot app depot manifest' o indica el DepotID por defecto para listas/tablas de ManifestIDs."},
                        status=400,
                    )
                now = int(time.time())
                with _db_lock:
                    conn = get_db()
                    try:
                        conn.executemany(
                            """
                            INSERT INTO custom_versions (app_id, version, release_date, label, os, depots_json, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            [
                                (aid, r["version"], r["date"], r["label"], r["os"], json.dumps(r["depots"]), now)
                                for r in parsed_rows
                            ],
                        )
                        conn.commit()
                    finally:
                        conn.close()
                _invalidate_catalog_cache()
                return self._send_json(
                    {"added": len(parsed_rows), "historical_versions": get_historical_versions(aid)},
                    status=201,
                )

            m_add_ver = re.fullmatch(r"/api/app/(\d{1,10})/versions", path)
            if m_add_ver:
                aid = m_add_ver.group(1)
                version = str(body.get("version") or "").strip()[:60]
                release_date = str(body.get("date") or "").strip()[:30]
                label = str(body.get("label") or "").strip()[:140]
                os_name = str(body.get("os") or "windows").strip().lower()[:20]
                depots_raw = body.get("depots")
                raw_cmd = str(body.get("command_text") or "").strip()
                depots_clean: dict[str, str] = {}
                if isinstance(depots_raw, dict):
                    for dk, mv in depots_raw.items():
                        dks = re.sub(r"\D", "", str(dk))
                        mvs = re.sub(r"\D", "", str(mv))
                        if dks and mvs:
                            depots_clean[dks] = mvs
                if not depots_clean and raw_cmd:
                    parsed_cmd = parse_pasted_input(raw_cmd, {"app_id": aid})
                    for it in parsed_cmd.get("items") or []:
                        if it.get("depot_id") and it.get("manifest_id"):
                            depots_clean[str(it["depot_id"])] = str(it["manifest_id"])
                if not version or not depots_clean:
                    return self._send_json(
                        {"error": "Indica un nombre de versión (ej. v1.4.5.1) y al menos un par DepotID + ManifestID."},
                        status=400,
                    )
                with _db_lock:
                    conn = get_db()
                    try:
                        conn.execute(
                            """
                            INSERT INTO custom_versions (app_id, version, release_date, label, os, depots_json, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (aid, version, release_date, label, os_name, json.dumps(depots_clean), int(time.time())),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                _invalidate_catalog_cache()
                return self._send_json({"historical_versions": get_historical_versions(aid)}, status=201)

            if path == "/api/profiles":
                name = str(body.get("name") or "").strip()[:140]
                items = body.get("items") or []
                if not name or not isinstance(items, list) or not items:
                    return self._send_json({"error": "Debes indicar un nombre y al menos un depot en la cola."}, status=400)
                first = items[0] if isinstance(items[0], dict) else {}
                app_id = str(body.get("app_id") or first.get("app_id") or "").strip()
                app_name = str(body.get("app_name") or first.get("app_name") or f"App {app_id}").strip()[:140]
                version_label = str(body.get("version_label") or first.get("branch") or "").strip()[:100]
                notes = str(body.get("notes") or "").strip()[:1000]
                tags_raw = body.get("tags") or []
                tags = [str(t).strip()[:32] for t in tags_raw if str(t).strip()][:8]
                now = int(time.time())
                with _db_lock:
                    conn = get_db()
                    try:
                        cur = conn.execute(
                            """
                            INSERT INTO profiles (name, app_id, app_name, version_label, notes, tags, items_json, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (name, app_id, app_name, version_label, notes, json.dumps(tags, ensure_ascii=False), json.dumps(items, ensure_ascii=False), now, now),
                        )
                        conn.commit()
                        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (cur.lastrowid,)).fetchone()
                        return self._send_json({"profile": row_to_profile(row)}, status=201)
                    finally:
                        conn.close()

            if path == "/api/profiles/import":
                incoming = body.get("profiles")
                if not isinstance(incoming, list):
                    return self._send_json({"error": "Formato inválido: se esperaba un array 'profiles'."}, status=400)
                imported = 0
                now = int(time.time())
                with _db_lock:
                    conn = get_db()
                    try:
                        for p in incoming[:50]:
                            if not isinstance(p, dict):
                                continue
                            nm = str(p.get("name") or "").strip()[:140]
                            its = p.get("items")
                            if not nm or not isinstance(its, list) or not its:
                                continue
                            aid = str(p.get("app_id") or its[0].get("app_id") or "")
                            aname = str(p.get("app_name") or its[0].get("app_name") or f"App {aid}")[:140]
                            vlab = str(p.get("version_label") or "")[:100]
                            notes = str(p.get("notes") or "")[:1000]
                            tags = [str(t).strip()[:32] for t in (p.get("tags") or []) if str(t).strip()][:8]
                            conn.execute(
                                """
                                INSERT INTO profiles (name, app_id, app_name, version_label, notes, tags, items_json, created_at, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (nm, aid, aname, vlab, notes, json.dumps(tags, ensure_ascii=False), json.dumps(its, ensure_ascii=False), now, now),
                            )
                            imported += 1
                        conn.commit()
                    finally:
                        conn.close()
                return self._send_json({"imported": imported})

            return self._send_json({"error": "Ruta API no encontrada"}, status=404)
        except Exception as exc:
            return self._send_json({"error": f"Error interno: {exc}"}, status=500)

    def do_PUT(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        m = re.fullmatch(r"/api/profiles/(\d+)", path)
        if not m:
            return self._send_json({"error": "Ruta no encontrada"}, status=404)
        pid = int(m.group(1))
        try:
            body = self._read_json_body()
        except Exception as exc:
            return self._send_json({"error": f"JSON inválido: {exc}"}, status=400)

        with _db_lock:
            conn = get_db()
            try:
                existing = conn.execute("SELECT * FROM profiles WHERE id = ?", (pid,)).fetchone()
                if not existing:
                    return self._send_json({"error": "Perfil no encontrado"}, status=404)
                name = str(body.get("name") if body.get("name") is not None else existing["name"]).strip()[:140]
                version_label = str(body.get("version_label") if body.get("version_label") is not None else existing["version_label"]).strip()[:100]
                notes = str(body.get("notes") if body.get("notes") is not None else existing["notes"]).strip()[:1000]
                tags = json.dumps(
                    [str(t).strip()[:32] for t in body["tags"] if str(t).strip()][:8], ensure_ascii=False
                ) if isinstance(body.get("tags"), list) else existing["tags"]
                items_json = json.dumps(body["items"], ensure_ascii=False) if isinstance(body.get("items"), list) and body["items"] else existing["items_json"]
                now = int(time.time())
                conn.execute(
                    "UPDATE profiles SET name=?, version_label=?, notes=?, tags=?, items_json=?, updated_at=? WHERE id=?",
                    (name, version_label, notes, tags, items_json, now, pid),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM profiles WHERE id = ?", (pid,)).fetchone()
                return self._send_json({"profile": row_to_profile(row)})
            finally:
                conn.close()

    def do_DELETE(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/library":
            with _db_lock:
                conn = get_db()
                try:
                    conn.execute("DELETE FROM owned_games")
                    conn.commit()
                finally:
                    conn.close()
            return self._send_json({"ok": True, "library": get_library_payload()})
        mlib = re.fullmatch(r"/api/library/(\d{1,10})", path)
        if mlib:
            aid = mlib.group(1)
            with _db_lock:
                conn = get_db()
                try:
                    cur = conn.execute("DELETE FROM owned_games WHERE app_id = ?", (aid,))
                    conn.commit()
                    if cur.rowcount == 0:
                        return self._send_json({"error": "Juego no encontrado en tu biblioteca"}, status=404)
                finally:
                    conn.close()
            return self._send_json({"ok": True, "app_id": aid})
        mv = re.fullmatch(r"/api/versions/(\d+)", path)
        if mv:
            vid = int(mv.group(1))
            with _db_lock:
                conn = get_db()
                try:
                    cur = conn.execute("DELETE FROM custom_versions WHERE id = ?", (vid,))
                    conn.commit()
                    if cur.rowcount == 0:
                        return self._send_json({"error": "Versión no encontrada"}, status=404)
                    _invalidate_catalog_cache()
                    return self._send_json({"deleted": vid})
                finally:
                    conn.close()
        m = re.fullmatch(r"/api/profiles/(\d+)", path)
        if not m:
            return self._send_json({"error": "Ruta no encontrada"}, status=404)
        pid = int(m.group(1))
        with _db_lock:
            conn = get_db()
            try:
                cur = conn.execute("DELETE FROM profiles WHERE id = ?", (pid,))
                conn.commit()
                if cur.rowcount == 0:
                    return self._send_json({"error": "Perfil no encontrado"}, status=404)
                return self._send_json({"deleted": pid})
            finally:
                conn.close()


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    try:
        init_db()
        host = os.environ.get("HOST", "0.0.0.0")
        port_env = os.environ.get("PORT", "").strip()
        base_port = int(port_env) if port_env else 8000
        ThreadingHTTPServer.allow_reuse_address = True

        httpd = None
        bound_port = base_port
        last_err: OSError | None = None
        candidates = [base_port] if port_env else list(range(base_port, base_port + 21))
        for p in candidates:
            try:
                httpd = ThreadingHTTPServer((host, p), RetroDepotHandler)
                bound_port = p
                break
            except OSError as exc:
                last_err = exc
                if getattr(exc, "errno", None) in (98, 48, 10048) or getattr(exc, "winerror", None) == 10048:
                    continue
                raise

        if httpd is None:
            raise OSError(f"No se encontro ningun puerto libre entre {base_port} y {base_port + 20}: {last_err}")

        if bound_port != base_port:
            print(f"[AVISO] El puerto {base_port} estaba ocupado; usando http://localhost:{bound_port}", flush=True)
        print(f"RetroDepot activo en http://{host}:{bound_port}", flush=True)
        print(f"Abre en tu navegador: http://localhost:{bound_port}", flush=True)

        if os.environ.get("OPEN_BROWSER", "").strip() in ("1", "true", "TRUE", "yes"):
            import webbrowser

            url = f"http://localhost:{bound_port}"
            threading.Timer(0.7, lambda: webbrowser.open(url)).start()

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nDeteniendo RetroDepot...", flush=True)
        finally:
            httpd.server_close()
    except Exception as exc:
        import traceback

        print(f"\n[ERROR FATAL] No se pudo iniciar RetroDepot: {exc}", file=sys.stderr, flush=True)
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
