#!/usr/bin/env python3
"""
RetroDepot — Generador seguro de comandos, scripts (.bat / .ps1 / .sh)
y analizador de archivos appmanifest_*.acf (formato VDF de Valve).

Solo genera comandos oficiales para Steam Console (`download_depot`)
y el cliente de código abierto `SteamRE/DepotDownloader`.
Requiere licencia válida en Steam; nunca almacena contraseñas.
"""

from __future__ import annotations

import re
import time
from typing import Any

DIGITS_RE = re.compile(r"^\d{1,22}$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._\-+]{1,80}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-@]{1,64}$")

DEFAULT_DD_VERSION = "DepotDownloader_3.4.0"
OFFICIAL_DD_BASE = "https://github.com/SteamRE/DepotDownloader/releases/download"


def clean_digits(val: Any) -> str:
    s = str(val or "").strip()
    if DIGITS_RE.match(s):
        return s
    return ""


def clean_branch(val: Any) -> str:
    s = str(val or "").strip()
    if s and BRANCH_RE.match(s):
        return s
    return ""


def clean_branch_password(val: Any) -> str:
    """Sanea una clave pública de rama beta del desarrollador (nunca la contraseña de Steam)."""
    s = str(val or "").strip()
    if not s:
        return ""
    s = re.sub(r'[\r\n\x00|&;<>`$"\']', "", s)
    return s[:80]


def clean_username(val: Any) -> str:
    s = str(val or "").strip()
    if s and USERNAME_RE.match(s):
        return s
    return ""


def clean_path(val: Any, fallback: str) -> str:
    s = str(val or "").strip()
    if not s:
        return fallback
    # Eliminar saltos de línea y caracteres de control / redirección peligrosos
    s = re.sub(r'[\r\n\x00|&;<>`$]', "", s).strip()
    return s or fallback


def clean_folder_name(val: Any, fallback: str = "SteamGame") -> str:
    s = str(val or "").strip()
    s = re.sub(r'[<>:"/\\|?*\r\n\x00`$;&]', "", s).strip(" .")
    return s or fallback


def sh_quote(s: str) -> str:
    """Escapado POSIX estricto con comillas simples."""
    return "'" + s.replace("'", "'\"'\"'") + "'"


def ps_quote(s: str) -> str:
    """Escapado PowerShell estricto con comillas simples."""
    return "'" + s.replace("'", "''") + "'"


def bat_safe(s: str) -> str:
    """Sanea una cadena para ir dentro de comillas dobles en .bat (CMD)."""
    s = re.sub(r'["\r\n\x00|&<>^%!]', "", s)
    return s


def bat_escape_text(s: str) -> str:
    """Sanea texto para echo en .bat (escapando parentesis para no romper bloques if/for)."""
    clean = s.replace("·", "-").replace("—", "-").replace("–", "-")
    clean = re.sub(r'[\r\n\x00|&<>^%!"]', "", clean)
    return clean.replace("(", "^(").replace(")", "^)")


def normalize_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Valida y normaliza los elementos de la cola."""
    items: list[dict[str, Any]] = []
    for raw in raw_items or []:
        app_id = clean_digits(raw.get("app_id"))
        if not app_id:
            continue
        depot_id = clean_digits(raw.get("depot_id"))
        manifest_id = clean_digits(raw.get("manifest_id"))
        branch = clean_branch(raw.get("branch")) or "public"
        app_name = str(raw.get("app_name") or f"App {app_id}").strip()[:120]
        installdir = clean_folder_name(raw.get("installdir") or app_name, f"app_{app_id}")
        label = str(raw.get("label") or (f"Depot {depot_id}" if depot_id else f"Rama {branch}")).strip()[:120]
        mode = "branch" if raw.get("mode") == "branch" or not depot_id else "manifest"
        try:
            dl_bytes = max(0, int(raw.get("download_bytes") or 0))
        except (TypeError, ValueError):
            dl_bytes = 0
        try:
            size_bytes = max(0, int(raw.get("size_bytes") or 0))
        except (TypeError, ValueError):
            size_bytes = 0
        items.append(
            {
                "app_id": app_id,
                "depot_id": depot_id,
                "manifest_id": manifest_id,
                "branch": branch,
                "branch_password": clean_branch_password(raw.get("branch_password")),
                "app_name": app_name,
                "installdir": installdir,
                "label": label,
                "mode": mode,
                "os": str(raw.get("os") or "").strip().lower(),
                "language": str(raw.get("language") or "").strip().lower(),
                "download_bytes": dl_bytes,
                "size_bytes": size_bytes,
            }
        )
    return items


def clean_filelist(text: str) -> list[str]:
    lines: list[str] = []
    for raw in (text or "").splitlines():
        line = re.sub(r"[\r\n\x00]", "", raw).strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines[:500]


def group_items_by_app(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        groups.setdefault(it["app_id"], []).append(it)
    return groups


def build_dd_auth_args(options: dict[str, Any], shell: str = "generic") -> list[str]:
    auth_mode = str(options.get("auth_mode") or "saved").lower()
    remember = bool(options.get("remember_password", auth_mode == "saved"))
    no_mobile = bool(options.get("no_mobile", False))
    username = clean_username(options.get("username"))

    args: list[str] = []
    if auth_mode == "saved":
        # En scripts completos (.bat / .ps1 / .sh) se sustituye dinámicamente leyendo
        # C:\Games\RetroDepot\cuenta_steam.cfg (QR 1.ª vez -> -username + -remember-password después).
        if shell == "bat":
            return ["!AUTH_ARGS!"]
        if shell == "ps":
            return ["@authArgs"]
        if shell == "sh":
            return ['"${AUTH_ARGS[@]}"']
        user_token = (username.lower() if username else "TU_USUARIO_STEAM")
        args.extend(["-username", user_token, "-remember-password"])
        return args
    if auth_mode == "qr":
        args.append("-qr")
        if remember:
            args.append("-remember-password")
    elif auth_mode == "username":
        user_token = username or "TU_USUARIO_STEAM"
        if shell == "sh":
            args.extend(["-username", sh_quote(user_token)])
        elif shell == "ps":
            args.extend(["-username", ps_quote(user_token)])
        elif shell == "bat":
            args.extend(["-username", f'"{bat_safe(user_token)}"'])
        else:
            args.extend(["-username", user_token])
        if remember:
            args.append("-remember-password")
        if no_mobile:
            args.append("-no-mobile")
    # 'anonymous': no añade flags de usuario
    return args


def generate_account_setup_bat(win_out: str = r"C:\Games\RetroDepot", dd_tag: str = DEFAULT_DD_VERSION) -> str:
    """Genera un asistente .bat puro ASCII (CRLF, flat goto) para crear y gestionar
    C:\\Games\\RetroDepot\\cuenta_steam.cfg sin guardar jamas contrasenas en texto plano.
    """
    out_clean = bat_safe(clean_path(win_out, r"C:\Games\RetroDepot")).rstrip("\\")
    dd_tag_clean = dd_tag if re.match(r"^[A-Za-z0-9._\-]+$", dd_tag or "") else DEFAULT_DD_VERSION
    dd_win_url = f"{OFFICIAL_DD_BASE}/{dd_tag_clean}/DepotDownloader-windows-x64.zip"
    lines = [
        "@echo off",
        "setlocal EnableDelayedExpansion",
        "title RetroDepot - Configurar cuenta Steam guardada",
        f'set "OUT_BASE={out_clean}"',
        'set "CFG_FILE=!OUT_BASE!\\cuenta_steam.cfg"',
        'set "DD_DIR=!OUT_BASE!\\depotdownloader_bin"',
        'set "DD_BIN=!DD_DIR!\\DepotDownloader.exe"',
        f'set "DD_URL={dd_win_url}"',
        'if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1',
        "",
        ":menu",
        "cls",
        "call :load_cfg",
        "echo ============================================================",
        "echo   RetroDepot - Cuenta Steam guardada ^(sin repetir QR^)",
        "echo ============================================================",
        "echo.",
        "echo   Carpeta base : !OUT_BASE!",
        "echo   Archivo cfg  : !CFG_FILE!",
        'if defined STEAM_USER (',
        "    echo   Usuario      : !STEAM_USER!",
        ") else (",
        "    echo   Usuario      : ^(no configurado todavia^)",
        ")",
        'if "!SESSION_SAVED!"=="1" (',
        "    echo   Estado token : ACTIVO - no pedira QR en proximas descargas",
        ") else (",
        "    echo   Estado token : PENDIENTE - pedira QR solo la primera vez",
        ")",
        "echo.",
        "echo   SEGURIDAD: En cuenta_steam.cfg SOLO se guarda tu nombre de",
        "echo   usuario. NUNCA se guarda tu contrasena. El token oficial",
        "echo   revocable lo gestiona DepotDownloader ^(account.config^).",
        "echo.",
        "echo   [1] Guardar usuario y vincular con QR AHORA ^(recomendado^)",
        "echo   [2] Guardar solo usuario en cuenta_steam.cfg ^(QR al descargar^)",
        "echo   [3] Abrir cuenta_steam.cfg en el Bloc de notas",
        "echo   [4] Cerrar sesion local ^(borrar cuenta_steam.cfg y tokens^)",
        "echo   [5] Abrir carpeta !OUT_BASE! en el Explorador",
        "echo   [6] Salir",
        "echo.",
        'set "OPT="',
        'set /p OPT="Elige una opcion [1-6]: "',
        'if "!OPT!"=="1" goto opt_qr_now',
        'if "!OPT!"=="2" goto opt_user_only',
        'if "!OPT!"=="3" goto opt_open_cfg',
        'if "!OPT!"=="4" goto opt_logout',
        'if "!OPT!"=="5" goto opt_open_dir',
        'if "!OPT!"=="6" goto done',
        "goto menu",
        "",
        ":opt_user_only",
        "echo.",
        "call :ask_user",
        'if not defined STEAM_USER goto menu',
        "call :save_cfg 0",
        "echo.",
        "echo [OK] Guardado !CFG_FILE! con usuario: !STEAM_USER!",
        "echo En tu proxima descarga escanearas el QR UNA sola vez y quedara guardado.",
        "echo.",
        "pause",
        "goto menu",
        "",
        ":opt_qr_now",
        "echo.",
        "call :ask_user",
        'if not defined STEAM_USER goto menu',
        "call :ensure_dd",
        'if not exist "!DD_BIN!" goto dd_fail',
        "call :save_cfg 0",
        "echo.",
        "echo Escribe el AppID de un juego que tengas en Steam para comprobar",
        "echo ^(ej. 945360 para Among Us, 105600 para Terraria^) o pulsa Enter",
        "echo para usar 228980 ^(Steamworks Redist, no descarga archivos^):",
        'set "TEST_APP="',
        'set /p TEST_APP="AppID de prueba [228980]: "',
        'if not defined TEST_APP set "TEST_APP=228980"',
        'set "TEST_APP=!TEST_APP: =!"',
        'for /f "delims=0123456789" %%X in ("!TEST_APP!") do set "TEST_APP=228980"',
        "echo.",
        "echo [*] Escanea el codigo QR con la app movil oficial de Steam...",
        "echo     ^(Solo lee el manifiesto, no descarga el juego^).",
        "echo.",
        '"!DD_BIN!" -app !TEST_APP! -manifest-only -qr -remember-password',
        'set "QR_RC=!errorlevel!"',
        "echo.",
        "call :save_cfg 1",
        'if "!QR_RC!"=="0" goto qr_ok',
        "echo [AVISO] DepotDownloader devolvio codigo !QR_RC!.",
        "echo Si llegaste a aprobar el QR en el movil y salio 'Got session token',",
        "echo el token ya quedo guardado. Si cancelaste el QR, elige [1] otra vez.",
        "echo.",
        "pause",
        "goto menu",
        "",
        ":qr_ok",
        "echo [OK] Sesion vinculada y guardada en !CFG_FILE!",
        "echo A partir de ahora los scripts de RetroDepot usaran tu cuenta sin QR.",
        "echo.",
        "pause",
        "goto menu",
        "",
        ":dd_fail",
        "echo.",
        "echo [ERROR] No se pudo descargar DepotDownloader.exe en !DD_DIR!",
        f"echo Descargalo manualmente desde: https://github.com/SteamRE/DepotDownloader/releases/tag/{dd_tag_clean}",
        "echo.",
        "pause",
        "goto menu",
        "",
        ":opt_open_cfg",
        'if not exist "!CFG_FILE!" call :save_cfg 0',
        'start "" notepad.exe "!CFG_FILE!"',
        "goto menu",
        "",
        ":opt_logout",
        "echo.",
        'set "CONF="',
        'set /p CONF="Seguro que quieres borrar cuenta_steam.cfg y el token local? [S/N]: "',
        'if /I not "!CONF!"=="S" goto menu',
        'if exist "!CFG_FILE!" del /f /q "!CFG_FILE!" >nul 2>&1',
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "$base = Join-Path $env:LOCALAPPDATA \'IsolatedStorage\'; if (Test-Path $base) { Get-ChildItem -Path $base -Recurse -Filter \'account.config\' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue }"',
        'set "STEAM_USER="',
        'set "SESSION_SAVED=0"',
        "echo [OK] Sesion local eliminada.",
        "echo Para revocar tambien en los servidores de Valve: Steam ^> Seguridad ^> Desautorizar dispositivos.",
        "echo.",
        "pause",
        "goto menu",
        "",
        ":opt_open_dir",
        'if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1',
        'start "" explorer.exe "!OUT_BASE!"',
        "goto menu",
        "",
        ":load_cfg",
        'set "STEAM_USER="',
        'set "SESSION_SAVED=0"',
        'if not exist "!CFG_FILE!" exit /b 0',
        'for /f "usebackq eol=# tokens=1,* delims==" %%A in ("!CFG_FILE!") do (',
        '    if /I "%%~A"=="STEAM_USER" set "STEAM_USER=%%~B"',
        '    if /I "%%~A"=="SESSION_SAVED" set "SESSION_SAVED=%%~B"',
        ")",
        "exit /b 0",
        "",
        ":ask_user",
        "echo Escribe tu NOMBRE DE USUARIO de Steam ^(el de iniciar sesion^).",
        "echo IMPORTANTE: NO es tu apodo de perfil ni tu correo electronico.",
        "echo Lo puedes ver en Steam arriba a la derecha ^> Detalles de la cuenta.",
        'set "RAW_USER="',
        'set /p RAW_USER="Usuario Steam (en minusculas): "',
        'if not defined RAW_USER exit /b 0',
        'set "RAW_USER=!RAW_USER: =!"',
        'set "RAW_USER=!RAW_USER:"=!"',
        'for %%L in (a b c d e f g h i j k l m n o p q r s t u v w x y z) do set "RAW_USER=!RAW_USER:%%L=%%L!"',
        'if defined RAW_USER set "STEAM_USER=!RAW_USER!"',
        "exit /b 0",
        "",
        ":save_cfg",
        'set "SAV_FLAG=%~1"',
        'if not defined SAV_FLAG set "SAV_FLAG=0"',
        'if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1',
        '> "!CFG_FILE!" echo # RetroDepot - Cuenta Steam guardada ^(sin contrasena^)',
        '>> "!CFG_FILE!" echo # El token oficial revocable lo guarda DepotDownloader en Windows ^(IsolatedStorage / account.config^).',
        '>> "!CFG_FILE!" echo # NO escribas tu contrasena de Steam en este archivo.',
        '>> "!CFG_FILE!" echo # Para cambiar de cuenta o volver a escanear QR, borra este archivo o abre Configurar_Cuenta_Steam.bat.',
        '>> "!CFG_FILE!" echo STEAM_USER=!STEAM_USER!',
        '>> "!CFG_FILE!" echo SESSION_SAVED=!SAV_FLAG!',
        '>> "!CFG_FILE!" echo DD_BIN=!DD_BIN!',
        'set "SESSION_SAVED=!SAV_FLAG!"',
        "exit /b 0",
        "",
        ":ensure_dd",
        'if exist "!DD_BIN!" exit /b 0',
        f'echo [*] Descargando DepotDownloader oficial {bat_escape_text(dd_tag_clean)} en !DD_DIR!...',
        'if not exist "!DD_DIR!" mkdir "!DD_DIR!" >nul 2>&1',
        'set "DD_ZIP=!OUT_BASE!\\dd_tmp.zip"',
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $ProgressPreference = \'SilentlyContinue\'; Invoke-WebRequest -Uri $env:DD_URL -OutFile $env:DD_ZIP -UseBasicParsing; Expand-Archive -Path $env:DD_ZIP -DestinationPath $env:DD_DIR -Force; Remove-Item $env:DD_ZIP -Force -ErrorAction SilentlyContinue"',
        "exit /b 0",
        "",
        ":done",
        "endlocal",
        "exit /b 0",
    ]
    return "\r\n".join(lines) + "\r\n"


def build_steam_console_commands(items: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    warnings: list[str] = []
    folders: list[str] = []

    seen_folders: set[str] = set()
    for it in items:
        app_id = it["app_id"]
        depot_id = it["depot_id"]
        manifest_id = it["manifest_id"]
        if it["mode"] == "branch" or not depot_id:
            warnings.append(
                f"App {app_id} ({it['app_name']}): la consola de Steam requiere un DepotID concreto; "
                f"para descargar la rama completa '{it['branch']}', usa DepotDownloader o las Propiedades → Betas de Steam."
            )
            continue
        if manifest_id:
            lines.append(f"download_depot {app_id} {depot_id} {manifest_id}")
        else:
            lines.append(f"download_depot {app_id} {depot_id}")
            warnings.append(
                f"Depot {depot_id} no tiene ManifestID indicado: descargará la versión actual de la rama pública."
            )
        folder = f"steamapps/content/app_{app_id}/depot_{depot_id}"
        if folder not in seen_folders:
            seen_folders.add(folder)
            folders.append(folder)

    return {
        "commands": lines,
        "text": "\n".join(lines),
        "warnings": warnings,
        "output_folders": folders,
        "console_uri": "steam://open/console",
    }


def _dd_extra_flags(options: dict[str, Any], filelist_path: str | None, shell: str) -> list[str]:
    flags: list[str] = []
    if bool(options.get("validate", True)):
        flags.append("-validate")
    try:
        max_dl = int(options.get("max_downloads") or 8)
    except (TypeError, ValueError):
        max_dl = 8
    max_dl = max(1, min(16, max_dl))
    if max_dl != 8:
        flags.extend(["-max-downloads", str(max_dl)])
    if bool(options.get("manifest_only", False)):
        flags.append("-manifest-only")
    if bool(options.get("all_platforms", False)):
        flags.append("-all-platforms")
    else:
        target_os = str(options.get("branch_os") or "").strip().lower()
        if target_os in ("windows", "macos", "linux"):
            flags.extend(["-os", target_os])
    if bool(options.get("all_archs", False)):
        flags.append("-all-archs")
    else:
        target_arch = str(options.get("branch_arch") or "").strip()
        if target_arch in ("32", "64"):
            flags.extend(["-osarch", target_arch])
    if bool(options.get("all_languages", False)):
        flags.append("-all-languages")
    else:
        target_lang = str(options.get("branch_lang") or "").strip().lower()
        if target_lang and re.match(r"^[a-z]{2,20}$", target_lang):
            flags.extend(["-language", target_lang])
    global_bp = clean_branch_password(options.get("branch_password"))
    if global_bp and not options.get("_skip_global_bp"):
        if shell == "sh":
            flags.extend(["-branchpassword", sh_quote(global_bp)])
        elif shell == "ps":
            flags.extend(["-branchpassword", ps_quote(global_bp)])
        elif shell == "bat":
            flags.extend(["-branchpassword", f'"{bat_safe(global_bp)}"'])
        else:
            flags.extend(["-branchpassword", global_bp])
    if filelist_path:
        if shell == "sh":
            flags.extend(["-filelist", sh_quote(filelist_path)])
        elif shell == "ps":
            flags.extend(["-filelist", ps_quote(filelist_path)])
        elif shell == "bat":
            flags.extend(["-filelist", f'"{bat_safe(filelist_path)}"'])
        else:
            flags.extend(["-filelist", filelist_path])
    return flags


def _compose_dd_invocations(
    items: list[dict[str, Any]],
    options: dict[str, Any],
    binary: str,
    shell: str,
    out_base: str,
    sep: str,
    filelist_path: str | None,
) -> list[dict[str, str]]:
    """Genera la lista de invocaciones a DepotDownloader."""
    combine = bool(options.get("combine_depots", True))
    auth_args = build_dd_auth_args(options, shell=shell)
    extra_args = _dd_extra_flags(options, filelist_path=filelist_path, shell=shell)
    invocations: list[dict[str, str]] = []

    def q(val: str) -> str:
        if shell == "sh":
            return sh_quote(val)
        if shell == "ps":
            return ps_quote(val)
        if shell == "bat":
            return f'"{bat_safe(val)}"'
        return f'"{val}"' if " " in val else val

    groups = group_items_by_app(items)
    for app_id, app_items in groups.items():
        first = app_items[0]
        tag = clean_folder_name(first["branch"] or "legacy", "legacy")
        folder_leaf = clean_folder_name(f"{first['installdir']}_{tag}", f"app_{app_id}_{tag}")
        target_dir = f"{out_base.rstrip('/\\\\')}{sep}{folder_leaf}"

        branch_items = [x for x in app_items if x["mode"] == "branch" or not x["depot_id"]]
        manifest_items = [x for x in app_items if x["mode"] == "manifest" and x["depot_id"]]

        # Descargas por rama completa
        seen_branches: set[str] = set()
        for bi in branch_items:
            br = bi["branch"] or "public"
            if br in seen_branches:
                continue
            seen_branches.add(br)
            b_leaf = clean_folder_name(f"{bi['installdir']}_{br}", f"app_{app_id}_{br}")
            b_dir = f"{out_base.rstrip('/\\\\')}{sep}{b_leaf}"
            parts = [binary, "-app", app_id, "-branch", q(br)]
            bp = bi.get("branch_password") or ""
            if bp:
                parts.extend(["-branchpassword", q(bp)])
                b_extra = _dd_extra_flags(dict(options, _skip_global_bp=True), filelist_path=filelist_path, shell=shell)
            else:
                b_extra = extra_args
            parts.extend(["-dir", q(b_dir)])
            parts.extend(auth_args)
            parts.extend(b_extra)
            invocations.append(
                {
                    "app_id": app_id,
                    "app_name": bi["app_name"],
                    "installdir": bi["installdir"],
                    "target_dir": b_dir,
                    "summary": f"{bi['app_name']} (App {app_id}) · Rama '{br}'",
                    "command": " ".join(parts),
                }
            )

        # Descargas por depot + manifest
        if manifest_items:
            with_manifest = [x for x in manifest_items if x["manifest_id"]]
            without_manifest = [x for x in manifest_items if not x["manifest_id"]]

            if combine and len(with_manifest) > 1:
                depots_str = " ".join(x["depot_id"] for x in with_manifest)
                manifests_str = " ".join(x["manifest_id"] for x in with_manifest)
                parts = [
                    binary,
                    "-app",
                    app_id,
                    "-depot",
                    depots_str,
                    "-manifest",
                    manifests_str,
                    "-dir",
                    q(target_dir),
                ]
                parts.extend(auth_args)
                parts.extend(extra_args)
                invocations.append(
                    {
                        "app_id": app_id,
                        "app_name": first["app_name"],
                        "installdir": first["installdir"],
                        "target_dir": target_dir,
                        "summary": f"{first['app_name']} (App {app_id}) · {len(with_manifest)} depots combinados",
                        "command": " ".join(parts),
                    }
                )
            else:
                for mi in with_manifest:
                    parts = [
                        binary,
                        "-app",
                        app_id,
                        "-depot",
                        mi["depot_id"],
                        "-manifest",
                        mi["manifest_id"],
                        "-dir",
                        q(target_dir),
                    ]
                    parts.extend(auth_args)
                    parts.extend(extra_args)
                    invocations.append(
                        {
                            "app_id": app_id,
                            "app_name": mi["app_name"],
                            "installdir": mi["installdir"],
                            "target_dir": target_dir,
                            "summary": f"{mi['app_name']} · Depot {mi['depot_id']} / Manifest {mi['manifest_id']}",
                            "command": " ".join(parts),
                        }
                    )

            for mi in without_manifest:
                parts = [binary, "-app", app_id, "-depot", mi["depot_id"]]
                if mi["branch"] and mi["branch"] != "public":
                    parts.extend(["-branch", q(mi["branch"])])
                parts.extend(["-dir", q(target_dir)])
                parts.extend(auth_args)
                parts.extend(extra_args)
                invocations.append(
                    {
                        "app_id": app_id,
                        "app_name": mi["app_name"],
                        "installdir": mi["installdir"],
                        "target_dir": target_dir,
                        "summary": f"{mi['app_name']} · Depot {mi['depot_id']} (último de '{mi['branch']}')",
                        "command": " ".join(parts),
                    }
                )

    return invocations


def generate_all_scripts(
    raw_items: list[dict[str, Any]],
    options: dict[str, Any] | None = None,
    dd_tag: str = DEFAULT_DD_VERSION,
) -> dict[str, Any]:
    """Devuelve comandos rápidos y scripts descargables completos."""
    opts = options or {}
    items = normalize_items(raw_items)
    if not items:
        return {
            "empty": True,
            "quick_cli": "",
            "steam_console": build_steam_console_commands([]),
            "bat": "",
            "ps1": "",
            "sh": "",
            "undo_bat": "",
            "undo_sh": "",
            "filelist": "",
            "warnings": ["Añade al menos un depot o rama a la cola para generar los scripts."],
            "totals": {"count": 0, "download_bytes": 0, "size_bytes": 0},
        }

    dd_tag_clean = dd_tag if re.match(r"^[A-Za-z0-9._\-]+$", dd_tag or "") else DEFAULT_DD_VERSION
    filelist_lines = clean_filelist(str(opts.get("filelist") or ""))
    has_filelist = len(filelist_lines) > 0
    filelist_content = "\n".join(filelist_lines) + ("\n" if has_filelist else "")

    win_out = clean_path(opts.get("output_dir_win"), r"C:\Games\RetroDepot")
    unix_out = clean_path(opts.get("output_dir_unix"), "~/Games/RetroDepot")
    win_steam = clean_path(opts.get("steam_dir_win"), r"C:\Program Files (x86)\Steam")
    unix_steam = clean_path(opts.get("steam_dir_unix"), "~/.local/share/Steam")
    lock_acf = bool(opts.get("lock_acf", True))
    auto_install_dd = bool(opts.get("auto_install_dd", True))
    create_backup = bool(opts.get("create_backup", True))
    auth_mode = str(opts.get("auth_mode") or "saved").lower()
    preset_user = clean_username(opts.get("username")).lower()
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())

    warnings: list[str] = []
    if auth_mode == "username" and not clean_username(opts.get("username")):
        warnings.append(
            "Modo usuario activo sin nombre: reemplaza 'TU_USUARIO_STEAM' en el script. "
            "La contraseña se pedirá de forma segura al ejecutarlo."
        )
    if auth_mode == "anonymous":
        warnings.append(
            "El modo anónimo solo funciona con servidores dedicados y ciertas apps gratuitas; "
            "para juegos de pago de tu biblioteca usa Cuenta guardada, Código QR o Usuario."
        )

    # Comandos rápidos genéricos
    quick_inv = _compose_dd_invocations(
        items, opts, "DepotDownloader", "generic", win_out, "\\", "retrodepot_filelist.txt" if has_filelist else None
    )
    if auth_mode == "saved":
        qr_opts = dict(opts, auth_mode="qr", remember_password=True)
        qr_first = _compose_dd_invocations(
            items[:1], qr_opts, "DepotDownloader", "generic", win_out, "\\", "retrodepot_filelist.txt" if has_filelist else None
        )
        quick_lines = [
            f"# Cuenta guardada en: {win_out.rstrip(chr(92))}\\cuenta_steam.cfg (sin contraseña; token oficial en account.config)",
            "# 1.ª vez (escanea QR UNA sola vez para guardar el token oficial de Steam):",
            qr_first[0]["command"] if qr_first else "",
            "",
            "# 2.ª vez en adelante (ya NO pide QR ni contraseña):",
            *[inv["command"] for inv in quick_inv],
        ]
        quick_cli = "\n".join(x for x in quick_lines if x is not None)
    else:
        quick_cli = "\n".join(inv["command"] for inv in quick_inv)

    # Steam Console
    steam_console = build_steam_console_commands(items)

    # Apps únicas para bloqueo ACF / backup
    unique_apps: list[tuple[str, str, str]] = []
    seen_app: set[str] = set()
    for it in items:
        if it["app_id"] not in seen_app:
            seen_app.add(it["app_id"])
            unique_apps.append((it["app_id"], it["app_name"], it["installdir"]))

    # === 1. WINDOWS .BAT ===
    dd_win_url = f"{OFFICIAL_DD_BASE}/{dd_tag_clean}/DepotDownloader-windows-x64.zip"
    win_out_safe = bat_safe(win_out).rstrip("\\")
    bat_inv = _compose_dd_invocations(
        items, opts, '"!DD_BIN!"', "bat", win_out, "\\", "retrodepot_filelist.txt" if has_filelist else None
    )
    bat_lines = [
        "@echo off",
        "setlocal EnableDelayedExpansion",
        'cd /d "%~dp0"',
        "title RetroDepot - Descarga oficial de versiones de Steam",
        "echo ============================================================",
        "echo   RetroDepot - Downgrader oficial via DepotDownloader",
        f"echo   Generado: {stamp}",
        "echo   Requiere una cuenta de Steam propietaria del juego.",
        "echo   Ninguna contrasena se guarda en este script.",
        "echo ============================================================",
        "echo.",
        f'set "OUT_BASE={win_out_safe}"',
        'if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1',
        'set "DD_DIR=!OUT_BASE!\\depotdownloader_bin"',
        'set "DD_BIN="',
        'if exist "!DD_DIR!\\DepotDownloader.exe" set "DD_BIN=!DD_DIR!\\DepotDownloader.exe"',
        'if not defined DD_BIN if exist "%~dp0depotdownloader_bin\\DepotDownloader.exe" set "DD_BIN=%~dp0depotdownloader_bin\\DepotDownloader.exe"',
        'if not defined DD_BIN if exist "%~dp0DepotDownloader.exe" set "DD_BIN=%~dp0DepotDownloader.exe"',
        "if not defined DD_BIN (",
        '    for /f "delims=" %%D in (\'where DepotDownloader.exe 2^>nul\') do (',
        '        if not defined DD_BIN set "DD_BIN=%%~D"',
        "    )",
        ")",
    ]
    if auto_install_dd:
        bat_lines.extend(
            [
                "if not defined DD_BIN (",
                f'    echo [*] Descargando DepotDownloader oficial {bat_escape_text(dd_tag_clean)} en !DD_DIR!...',
                '    if not exist "!DD_DIR!" mkdir "!DD_DIR!"',
                '    set "DD_ZIP=!OUT_BASE!\\dd_tmp.zip"',
                f'    set "DD_URL={dd_win_url}"',
                '    powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $ProgressPreference = \'SilentlyContinue\'; Invoke-WebRequest -Uri $env:DD_URL -OutFile $env:DD_ZIP -UseBasicParsing; Expand-Archive -Path $env:DD_ZIP -DestinationPath $env:DD_DIR -Force; Remove-Item $env:DD_ZIP -Force -ErrorAction SilentlyContinue"',
                '    if exist "!DD_DIR!\\DepotDownloader.exe" set "DD_BIN=!DD_DIR!\\DepotDownloader.exe"',
                ")",
            ]
        )
    bat_lines.extend(
        [
            "if not defined DD_BIN (",
            "    echo.",
            "    echo [ERROR] No se pudo localizar ni descargar DepotDownloader.exe.",
            f"    echo Descargalo manualmente desde: https://github.com/SteamRE/DepotDownloader/releases/tag/{dd_tag_clean}",
            "    echo Extrae DepotDownloader.exe en !DD_DIR! y vuelve a abrir este script.",
            "    echo.",
            "    pause",
            "    exit /b 1",
            ")",
            "echo [OK] Usando DepotDownloader: !DD_BIN!",
        ]
    )
    if auth_mode == "saved":
        bat_lines.extend(
            [
                'set "CFG_FILE=!OUT_BASE!\\cuenta_steam.cfg"',
                'set "STEAM_USER="',
                'set "SESSION_SAVED=0"',
                'set "FIRST_LINK=0"',
                'if exist "!CFG_FILE!" (',
                '    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("!CFG_FILE!") do (',
                '        if /I "%%~A"=="STEAM_USER" set "STEAM_USER=%%~B"',
                '        if /I "%%~A"=="SESSION_SAVED" set "SESSION_SAVED=%%~B"',
                "    )",
                ")",
                f'if not defined STEAM_USER set "STEAM_USER={bat_safe(preset_user)}"',
                'if defined STEAM_USER if "!SESSION_SAVED!"=="1" goto use_saved_session',
                "echo.",
                "echo [CUENTA] Primera configuracion en !CFG_FILE!",
                "echo   Solo se guarda tu nombre de usuario ^(NUNCA tu contrasena^).",
                "echo   El token oficial revocable lo guarda DepotDownloader en Windows.",
                'if defined STEAM_USER goto have_steam_user',
                "echo   Escribe tu usuario de inicio de sesion de Steam ^(NO apodo ni correo^).",
                'set "RAW_USER="',
                'set /p RAW_USER="Usuario Steam (en minusculas): "',
                'if not defined RAW_USER goto have_steam_user',
                'set "RAW_USER=!RAW_USER: =!"',
                'set "RAW_USER=!RAW_USER:"=!"',
                'for %%L in (a b c d e f g h i j k l m n o p q r s t u v w x y z) do set "RAW_USER=!RAW_USER:%%L=%%L!"',
                'if defined RAW_USER set "STEAM_USER=!RAW_USER!"',
                ":have_steam_user",
                'if not defined STEAM_USER (',
                "    echo [AVISO] Sin usuario escrito: se usara QR esta vez sin guardar cuenta.",
                '    set "AUTH_ARGS=-qr -remember-password"',
                "    goto auth_ready",
                ")",
                "call :write_cfg 0",
                "echo [OK] Archivo creado: !CFG_FILE! ^(usuario: !STEAM_USER!^)",
                "echo.",
                "echo Como quieres vincular esta primera vez? ^(las siguientes ya NO pediran QR^)",
                "echo   [1] Escanear codigo QR con la app de Steam ^(recomendado, pulsa Enter^)",
                "echo   [2] Escribir contrasena oculta + Steam Guard una sola vez",
                'set "LINK_MODE="',
                'set /p LINK_MODE="Opcion [1/2]: "',
                'if "!LINK_MODE!"=="2" (',
                '    set "AUTH_ARGS=-username !STEAM_USER! -remember-password"',
                ") else (",
                '    set "AUTH_ARGS=-qr -remember-password"',
                ")",
                'set "FIRST_LINK=1"',
                "goto auth_ready",
                "",
                ":use_saved_session",
                "echo [OK] Cuenta guardada: !STEAM_USER! ^(!CFG_FILE!^)",
                "echo      Reutilizando token oficial de Steam ^(no pedira QR^).",
                'set "AUTH_ARGS=-username !STEAM_USER! -remember-password"',
                "",
                ":auth_ready",
            ]
        )
    bat_lines.extend(["echo.", ""])
    if has_filelist:
        bat_lines.append('echo Creando filtro retrodepot_filelist.txt...')
        bat_lines.append('del /f /q "%~dp0retrodepot_filelist.txt" >nul 2>&1')
        for fl in filelist_lines:
            bat_lines.append(f'>> "%~dp0retrodepot_filelist.txt" echo {bat_escape_text(fl)}')
        bat_lines.append("")

    for idx, inv in enumerate(bat_inv, 1):
        bat_lines.append(f"echo [{idx}/{len(bat_inv)}] {bat_escape_text(inv['summary'])}")
        bat_lines.append(inv["command"])
        bat_lines.append('set "DD_RC=!errorlevel!"')
        bat_lines.append('if not "!DD_RC!"=="0" (')
        bat_lines.append("    echo.")
        bat_lines.append("    echo [ERROR] La descarga fallo con codigo !DD_RC! o el manifest esta restringido por Steam/editor.")
        bat_lines.append("    echo Comprueba que tu cuenta posee el juego y que el ManifestID es correcto.")
        if auth_mode == "saved":
            bat_lines.append("    echo Si fallo la sesion guardada, borra !CFG_FILE! o abre Configurar_Cuenta_Steam.bat.")
        bat_lines.append("    echo.")
        bat_lines.append("    pause")
        bat_lines.append("    exit /b !DD_RC!")
        bat_lines.append(")")
        if auth_mode == "saved":
            bat_lines.append('if "!FIRST_LINK!"=="1" if defined STEAM_USER (')
            bat_lines.append("    call :write_cfg 1")
            bat_lines.append('    set "FIRST_LINK=0"')
            bat_lines.append('    set "AUTH_ARGS=-username !STEAM_USER! -remember-password"')
            bat_lines.append("    echo [OK] Token de sesion guardado en !CFG_FILE!. Ya no pedira QR.")
            bat_lines.append(")")
        bat_lines.append("echo.")

    bat_lines.append("echo ============================================================")
    bat_lines.append("echo   Descarga finalizada correctamente.")
    bat_lines.append(f"echo   Carpeta de salida: {bat_escape_text(win_out)}")
    if auth_mode == "saved":
        bat_lines.append("echo   Cuenta guardada  : !CFG_FILE!")
    bat_lines.append("echo ============================================================")
    bat_lines.append("echo.")
    bat_lines.append("echo Siguientes pasos recomendados:")
    bat_lines.append("echo   1. Cierra Steam antes de sustituir archivos del juego.")
    bat_lines.append("echo   2. Haz copia de seguridad de tu carpeta actual del juego.")
    bat_lines.append("echo   3. Copia los archivos descargados a steamapps\\common\\^<juego^>.")

    if lock_acf:
        bat_lines.append("echo.")
        bat_lines.append('set "LOCKACF="')
        bat_lines.append('set /p LOCKACF="Deseas bloquear appmanifest_*.acf como solo lectura para evitar auto-actualizaciones? [S/N]: "')
        bat_lines.append('if /I "!LOCKACF!"=="S" (')
        for aid, aname, _ in unique_apps:
            acf_path = f"{bat_safe(win_steam)}\\steamapps\\appmanifest_{aid}.acf"
            bat_lines.append(f'    set "ACF_FILE={acf_path}"')
            bat_lines.append('    if exist "!ACF_FILE!" (')
            bat_lines.append('        attrib +R "!ACF_FILE!"')
            bat_lines.append("        echo [OK] Bloqueado: !ACF_FILE!")
            bat_lines.append("    ) else (")
            bat_lines.append("        echo [AVISO] No encontrado en ruta por defecto: !ACF_FILE!")
            bat_lines.append("    )")
        bat_lines.append(")")

    if auth_mode == "saved":
        bat_lines.extend(
            [
                "echo.",
                "pause",
                "endlocal",
                "exit /b 0",
                "",
                ":write_cfg",
                'set "W_SAV=%~1"',
                'if not defined W_SAV set "W_SAV=0"',
                'if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1',
                '> "!CFG_FILE!" echo # RetroDepot - Cuenta Steam guardada ^(sin contrasena^)',
                '>> "!CFG_FILE!" echo # El token oficial revocable lo guarda DepotDownloader en Windows ^(account.config^).',
                '>> "!CFG_FILE!" echo # NO escribas tu contrasena de Steam en este archivo.',
                '>> "!CFG_FILE!" echo # Para cambiar de cuenta o volver a escanear QR, borra este archivo.',
                '>> "!CFG_FILE!" echo STEAM_USER=!STEAM_USER!',
                '>> "!CFG_FILE!" echo SESSION_SAVED=!W_SAV!',
                '>> "!CFG_FILE!" echo DD_BIN=!DD_BIN!',
                "exit /b 0",
            ]
        )
    else:
        bat_lines.extend(["echo.", "pause", "endlocal"])
    bat_script = "\r\n".join(bat_lines) + "\r\n"

    # === 2. WINDOWS POWERSHELL .PS1 ===
    ps_inv = _compose_dd_invocations(
        items, opts, "& $ddExe", "ps", win_out, "\\", "$filelistPath" if has_filelist else None
    )
    ps_lines = [
        "#Requires -Version 5.1",
        "<#",
        "  RetroDepot — Script oficial de descarga de versiones anteriores de Steam",
        f"  Generado: {stamp}",
        "  Usa exclusivamente SteamRE/DepotDownloader (requiere licencia válida en Steam).",
        "  Ninguna contraseña se guarda ni se envía a terceros.",
        "#>",
        '$ErrorActionPreference = "Stop"',
        "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}",
        "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12",
        "",
        "$exitCode = 0",
        "try {",
        'Write-Host "============================================================" -ForegroundColor Cyan',
        'Write-Host "  RetroDepot · Descarga oficial via DepotDownloader" -ForegroundColor Cyan',
        'Write-Host "  Requiere cuenta de Steam propietaria del juego." -ForegroundColor Gray',
        'Write-Host "============================================================" -ForegroundColor Cyan',
        "",
        "$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }",
        f"$outBase = {ps_quote(win_out.rstrip(chr(92)))}",
        'New-Item -ItemType Directory -Force -Path $outBase | Out-Null',
        '# Usamos un unico DepotDownloader compartido en $outBase para que todos los scripts compartan el mismo token de sesion',
        '$ddDir = Join-Path $outBase "depotdownloader_bin"',
        '$ddExe = Join-Path $ddDir "DepotDownloader.exe"',
        'if (-not (Test-Path $ddExe)) {',
        '    $localSubExe = Join-Path $scriptDir "depotdownloader_bin\\DepotDownloader.exe"',
        '    $localExe = Join-Path $scriptDir "DepotDownloader.exe"',
        '    $inPath = Get-Command DepotDownloader.exe -ErrorAction SilentlyContinue',
        '    if (Test-Path $localSubExe) {',
        '        $ddExe = $localSubExe',
        '    } elseif (Test-Path $localExe) {',
        '        $ddExe = $localExe',
        '    } elseif ($inPath) {',
        '        $ddExe = $inPath.Source',
        "    } else {",
    ]
    if auto_install_dd:
        ps_lines.extend(
            [
                f'        $zipUrl = {ps_quote(dd_win_url)}',
                '        $zipPath = Join-Path $outBase "DepotDownloader-windows-x64.zip"',
                f'        Write-Host "[*] Descargando DepotDownloader oficial ({dd_tag_clean}) en $ddDir..." -ForegroundColor Yellow',
                '        New-Item -ItemType Directory -Force -Path $ddDir | Out-Null',
                '        Invoke-WebRequest -Uri $zipUrl -OutFile $zipPath -UseBasicParsing',
                '        Expand-Archive -Path $zipPath -DestinationPath $ddDir -Force',
                '        Remove-Item $zipPath -Force -ErrorAction SilentlyContinue',
                '        Write-Host "[OK] DepotDownloader listo en $ddExe" -ForegroundColor Green',
            ]
        )
    else:
        ps_lines.extend(
            [
                f'        Write-Host "[ERROR] Instala DepotDownloader desde https://github.com/SteamRE/DepotDownloader/releases/tag/{dd_tag_clean}" -ForegroundColor Red',
                "        exit 1",
            ]
        )
    ps_lines.extend(["    }", "}", ""])

    if auth_mode == "saved":
        ps_lines.extend(
            [
                '$accountCfg = Join-Path $outBase "cuenta_steam.cfg"',
                "function Save-RetroDepotAccount([string]$user, [int]$savedFlag) {",
                '    $cfgLines = @(',
                '        "# RetroDepot - Cuenta Steam guardada (sin contrasena)",',
                '        "# El token oficial revocable lo guarda DepotDownloader en Windows (account.config).",',
                '        "# NO escribas tu contrasena de Steam en este archivo.",',
                '        "# Para cambiar de cuenta o volver a escanear QR, borra este archivo.",',
                '        "STEAM_USER=$user",',
                '        "SESSION_SAVED=$savedFlag",',
                '        "DD_BIN=$ddExe"',
                "    )",
                '    $cfgLines | Set-Content -Path $accountCfg -Encoding ASCII',
                "}",
                f"$steamUser = {ps_quote(preset_user)}",
                "$sessionSaved = $false",
                "$firstLink = $false",
                'if (Test-Path $accountCfg) {',
                '    foreach ($line in (Get-Content -Path $accountCfg -ErrorAction SilentlyContinue)) {',
                '        if ($line -match "^\\s*#|^\\s*$") { continue }',
                '        $kv = $line -split "=", 2',
                '        if ($kv.Count -eq 2) {',
                '            $k = $kv[0].Trim().ToUpperInvariant()',
                '            $v = $kv[1].Trim()',
                '            if ($k -eq "STEAM_USER" -and $v) { $steamUser = ($v.ToLowerInvariant() -replace "[^a-z0-9_.\\-@]","") }',
                '            if ($k -eq "SESSION_SAVED" -and $v -eq "1") { $sessionSaved = $true }',
                "        }",
                "    }",
                "}",
                "if ($steamUser -and $sessionSaved) {",
                '    Write-Host "[OK] Cuenta guardada: $steamUser ($accountCfg)" -ForegroundColor Green',
                '    Write-Host "     Reutilizando token oficial de Steam (no pedirá QR)." -ForegroundColor Gray',
                '    $authArgs = @("-username", $steamUser, "-remember-password")',
                "} else {",
                '    Write-Host "[CUENTA] Primera configuración en $accountCfg" -ForegroundColor Yellow',
                '    Write-Host "  Solo se guarda tu nombre de usuario (NUNCA tu contraseña)." -ForegroundColor Gray',
                "    if (-not $steamUser) {",
                '        $rawU = Read-Host "Escribe tu usuario de inicio de sesión de Steam (NO apodo ni correo)"',
                '        $steamUser = (($rawU + "").Trim().ToLowerInvariant() -replace "[^a-z0-9_.\\-@]","")',
                "    }",
                "    if (-not $steamUser) {",
                '        Write-Host "[AVISO] Sin usuario escrito: se usará QR esta vez sin guardar cuenta." -ForegroundColor Yellow',
                '        $authArgs = @("-qr", "-remember-password")',
                "    } else {",
                "        Save-RetroDepotAccount -user $steamUser -savedFlag 0",
                '        Write-Host "[OK] Archivo creado: $accountCfg (usuario: $steamUser)" -ForegroundColor Green',
                '        Write-Host "  [1] Escanear código QR UNA sola vez (recomendado, pulsa Enter)"',
                '        Write-Host "  [2] Escribir contraseña oculta + Steam Guard una sola vez"',
                '        $pick = Read-Host "Elige método para vincular esta 1.ª vez [1/2]"',
                '        if ($pick -eq "2") {',
                '            $authArgs = @("-username", $steamUser, "-remember-password")',
                "        } else {",
                '            $authArgs = @("-qr", "-remember-password")',
                "        }",
                "        $firstLink = $true",
                "    }",
                "}",
                "",
            ]
        )

    if has_filelist:
        ps_lines.append('$filelistPath = Join-Path $scriptDir "retrodepot_filelist.txt"')
        ps_lines.append("@'")
        ps_lines.extend(filelist_lines)
        ps_lines.append("'@ | Set-Content -Path $filelistPath -Encoding UTF8")
        ps_lines.append("")

    for idx, inv in enumerate(ps_inv, 1):
        cmd_ps = inv["command"].replace("'$filelistPath'", "$filelistPath")
        ps_lines.append('Write-Host ""')
        ps_lines.append(f'Write-Host {ps_quote(f"[{idx}/{len(ps_inv)}] {inv["summary"]}")} -ForegroundColor Cyan')
        ps_lines.append(cmd_ps)
        ps_lines.append("if ($LASTEXITCODE -ne 0) {")
        err_hint = (
            "DepotDownloader devolvió código $LASTEXITCODE. Revisa que posees el juego, si el manifest sigue disponible, o borra $accountCfg si expiró el token."
            if auth_mode == "saved"
            else "DepotDownloader devolvió código $LASTEXITCODE. Revisa que posees el juego en Steam y si el manifest sigue disponible."
        )
        ps_lines.append(f'    throw "{err_hint}"')
        ps_lines.append("}")
        if auth_mode == "saved":
            ps_lines.append("if ($firstLink -and $steamUser) {")
            ps_lines.append("    Save-RetroDepotAccount -user $steamUser -savedFlag 1")
            ps_lines.append("    $firstLink = $false")
            ps_lines.append('    $authArgs = @("-username", $steamUser, "-remember-password")')
            ps_lines.append('    Write-Host "[OK] Token de sesión guardado en $accountCfg. Ya no pedirá QR." -ForegroundColor Green')
            ps_lines.append("}")
        ps_lines.append("")

    if create_backup:
        ps_lines.append(f"$steamDir = {ps_quote(win_steam)}")
        ps_lines.append('$apply = Read-Host "¿Quieres hacer copia de seguridad y aplicar los archivos a tu biblioteca de Steam? (S/N)"')
        ps_lines.append('if ($apply -match "^[SsYy]$") {')
        ps_lines.append('    $steamProc = Get-Process -Name "steam" -ErrorAction SilentlyContinue')
        ps_lines.append('    if ($steamProc) { Write-Host "[AVISO] Cierra Steam antes de copiar los archivos." -ForegroundColor Yellow }')
        seen_t: set[str] = set()
        for inv in ps_inv:
            key = f"{inv['app_id']}:{inv['target_dir']}"
            if key in seen_t:
                continue
            seen_t.add(key)
            ps_lines.append(f"    $gameDir = Join-Path $steamDir {ps_quote('steamapps\\common\\' + inv['installdir'])}")
            ps_lines.append(f"    $srcDir = {ps_quote(inv['target_dir'])}")
            ps_lines.append('    if (Test-Path $gameDir) {')
            ps_lines.append('        $bakDir = "${gameDir}_backup_$(Get-Date -Format yyyyMMdd_HHmmss)"')
            ps_lines.append('        Write-Host "[*] Renombrando carpeta actual a $bakDir ..." -ForegroundColor Yellow')
            ps_lines.append('        Rename-Item -Path $gameDir -NewName (Split-Path $bakDir -Leaf)')
            ps_lines.append("    }")
            ps_lines.append('    Write-Host "[*] Copiando versión descargada a $gameDir ..." -ForegroundColor Cyan')
            ps_lines.append('    New-Item -ItemType Directory -Force -Path $gameDir | Out-Null')
            ps_lines.append('    Copy-Item -Path (Join-Path $srcDir "*") -Destination $gameDir -Recurse -Force')
            ps_lines.append('    Write-Host "[OK] Instalado en $gameDir" -ForegroundColor Green')
        ps_lines.append("}")
        ps_lines.append("")

    if lock_acf:
        ps_lines.append(f"$steamDirLock = {ps_quote(win_steam)}")
        ps_lines.append('$lock = Read-Host "¿Bloquear appmanifest_*.acf como solo lectura para evitar auto-actualizaciones? (S/N)"')
        ps_lines.append('if ($lock -match "^[SsYy]$") {')
        for aid, _, _ in unique_apps:
            ps_lines.append(f'    $acf = Join-Path $steamDirLock "steamapps\\appmanifest_{aid}.acf"')
            ps_lines.append('    if (Test-Path $acf) {')
            ps_lines.append('        Set-ItemProperty -Path $acf -Name IsReadOnly -Value $true')
            ps_lines.append('        Write-Host "[OK] Bloqueado (solo lectura): $acf" -ForegroundColor Green')
            ps_lines.append('    } else {')
            ps_lines.append('        Write-Host "[AVISO] No encontrado: $acf (comprueba tu librería de Steam)" -ForegroundColor Yellow')
            ps_lines.append("    }")
        ps_lines.append("}")
        ps_lines.append("")

    ps_lines.extend(
        [
            'Write-Host "[LISTO] Proceso completado." -ForegroundColor Green',
            "} catch {",
            '    Write-Host ""',
            '    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red',
            '    $exitCode = if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { $LASTEXITCODE } else { 1 }',
            "} finally {",
            '    Write-Host ""',
            "    Read-Host 'Pulsa Enter para cerrar'",
            "}",
            "exit $exitCode",
        ]
    )
    ps1_script = "\r\n".join(ps_lines) + "\r\n"

    # === 3. LINUX / STEAM DECK / MACOS .SH ===
    sh_inv = _compose_dd_invocations(
        items, opts, '"$DD_BIN"', "sh", unix_out, "/", '"$FILELIST_PATH"' if has_filelist else None
    )
    unix_out_expr = '"$HOME/"' + sh_quote(unix_out[2:].rstrip("/")) if unix_out.startswith("~/") else sh_quote(unix_out.rstrip("/"))
    sh_lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        "# RetroDepot — Script oficial de descarga de versiones anteriores de Steam",
        f"# Generado: {stamp}",
        "# Compatible con Linux, Steam Deck (modo Escritorio) y macOS.",
        "# Usa exclusivamente SteamRE/DepotDownloader (requiere licencia válida en Steam).",
        "",
        'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        f"OUT_BASE={unix_out_expr}",
        'mkdir -p "$OUT_BASE"',
        'DD_DIR="$OUT_BASE/depotdownloader_bin"',
        'DD_BIN="$DD_DIR/DepotDownloader"',
        f'DD_TAG={sh_quote(dd_tag_clean)}',
        "",
        'echo "============================================================"',
        'echo "  RetroDepot · Descarga oficial via DepotDownloader"',
        'echo "  Requiere una cuenta de Steam propietaria del juego."',
        'echo "  Ninguna contraseña se guarda en este script."',
        'echo "============================================================"',
        "",
        'if [ -x "$DD_BIN" ]; then',
        '  :',
        'elif [ -x "$SCRIPT_DIR/DepotDownloader" ]; then',
        '  DD_BIN="$SCRIPT_DIR/DepotDownloader"',
        'elif command -v DepotDownloader >/dev/null 2>&1; then',
        '  DD_BIN="$(command -v DepotDownloader)"',
        "else",
    ]
    if auto_install_dd:
        sh_lines.extend(
            [
                '  OS_NAME="$(uname -s)"',
                '  ARCH_NAME="$(uname -m)"',
                '  case "$OS_NAME:$ARCH_NAME" in',
                '    Linux:x86_64)  ASSET="DepotDownloader-linux-x64.zip" ;;',
                '    Linux:aarch64) ASSET="DepotDownloader-linux-arm64.zip" ;;',
                '    Linux:armv7l)  ASSET="DepotDownloader-linux-arm.zip" ;;',
                '    Darwin:arm64)  ASSET="DepotDownloader-macos-arm64.zip" ;;',
                '    Darwin:x86_64) ASSET="DepotDownloader-macos-x64.zip" ;;',
                '    *) echo "[ERROR] Arquitectura no soportada automáticamente: $OS_NAME $ARCH_NAME"; exit 1 ;;',
                "  esac",
                '  URL="https://github.com/SteamRE/DepotDownloader/releases/download/${DD_TAG}/${ASSET}"',
                '  echo "[*] Descargando $ASSET oficial desde GitHub..."',
                '  mkdir -p "$DD_DIR"',
                '  TMP_ZIP="$OUT_BASE/$ASSET"',
                '  curl -fL "$URL" -o "$TMP_ZIP"',
                '  unzip -o "$TMP_ZIP" -d "$DD_DIR" >/dev/null',
                '  rm -f "$TMP_ZIP"',
                '  chmod +x "$DD_BIN"',
                '  echo "[OK] DepotDownloader listo en $DD_BIN"',
            ]
        )
    else:
        sh_lines.extend(
            [
                '  echo "[ERROR] Instala DepotDownloader desde https://github.com/SteamRE/DepotDownloader/releases"',
                '  exit 1',
            ]
        )
    sh_lines.extend(["fi", ""])

    if auth_mode == "saved":
        sh_lines.extend(
            [
                'CFG_FILE="$OUT_BASE/cuenta_steam.cfg"',
                f"STEAM_USER={sh_quote(preset_user)}",
                'SESSION_SAVED="0"',
                'FIRST_LINK="0"',
                'save_cfg() {',
                '  cat > "$CFG_FILE" <<EOF',
                "# RetroDepot - Cuenta Steam guardada (sin contrasena)",
                "# El token oficial revocable lo guarda DepotDownloader (account.config).",
                "# NO escribas tu contrasena de Steam en este archivo.",
                "STEAM_USER=${STEAM_USER}",
                "SESSION_SAVED=${1:-0}",
                "DD_BIN=${DD_BIN}",
                "EOF",
                '  chmod 600 "$CFG_FILE" 2>/dev/null || true',
                "}",
                'if [ -f "$CFG_FILE" ]; then',
                '  while IFS="=" read -r k v; do',
                '    case "$k" in',
                '      STEAM_USER) [ -n "$v" ] && STEAM_USER="$(printf "%s" "$v" | tr "[:upper:]" "[:lower:]" | tr -cd "a-z0-9_.@-")" ;;',
                '      SESSION_SAVED) SESSION_SAVED="$v" ;;',
                "    esac",
                '  done < "$CFG_FILE"',
                "fi",
                'if [ -n "$STEAM_USER" ] && [ "$SESSION_SAVED" = "1" ]; then',
                '  echo "[OK] Cuenta guardada: $STEAM_USER ($CFG_FILE) — sin pedir QR."',
                '  AUTH_ARGS=(-username "$STEAM_USER" -remember-password)',
                "else",
                '  echo "[CUENTA] Primera configuración en $CFG_FILE (sin contraseña)"',
                '  if [ -z "$STEAM_USER" ]; then',
                '    read -r -p "Usuario de inicio de sesión de Steam (NO apodo ni correo): " RAW_U',
                '    STEAM_USER="$(printf "%s" "$RAW_U" | tr "[:upper:]" "[:lower:]" | tr -cd "a-z0-9_.@-")"',
                "  fi",
                '  if [ -n "$STEAM_USER" ]; then',
                "    save_cfg 0",
                '    read -r -p "Vincular 1.ª vez con [1] QR (Enter) o [2] contraseña oculta: " PICK',
                '    if [ "$PICK" = "2" ]; then',
                '      AUTH_ARGS=(-username "$STEAM_USER" -remember-password)',
                "    else",
                '      AUTH_ARGS=(-qr -remember-password)',
                "    fi",
                '    FIRST_LINK="1"',
                "  else",
                '    AUTH_ARGS=(-qr -remember-password)',
                "  fi",
                "fi",
                "",
            ]
        )

    if has_filelist:
        sh_lines.append('FILELIST_PATH="$SCRIPT_DIR/retrodepot_filelist.txt"')
        sh_lines.append("cat <<'RETRODEPOT_EOF' > \"$FILELIST_PATH\"")
        sh_lines.extend(filelist_lines)
        sh_lines.append("RETRODEPOT_EOF")
        sh_lines.append("")

    for idx, inv in enumerate(sh_inv, 1):
        # Si target_dir empieza por ~/, emitir "$HOME/..."
        raw_cmd = inv["command"].replace("'\"$FILELIST_PATH\"'", '"$FILELIST_PATH"')
        if inv["target_dir"].startswith("~/"):
            quoted_old = sh_quote(inv["target_dir"])
            rel = inv["target_dir"][2:]
            quoted_new = '"$HOME/"' + sh_quote(rel)
            raw_cmd = raw_cmd.replace(quoted_old, quoted_new)
        sh_lines.append('echo ""')
        sh_lines.append(f'echo {sh_quote(f"[{idx}/{len(sh_inv)}] {inv["summary"]}")}')
        sh_lines.append(raw_cmd)
        if auth_mode == "saved":
            sh_lines.append('if [ "$FIRST_LINK" = "1" ] && [ -n "$STEAM_USER" ]; then')
            sh_lines.append("  save_cfg 1")
            sh_lines.append('  FIRST_LINK="0"')
            sh_lines.append('  AUTH_ARGS=(-username "$STEAM_USER" -remember-password)')
            sh_lines.append('  echo "[OK] Token de sesión guardado en $CFG_FILE. Ya no pedirá QR."')
            sh_lines.append("fi")
        sh_lines.append("")

    steam_expr = '"$HOME/"' + sh_quote(unix_steam[2:]) if unix_steam.startswith("~/") else sh_quote(unix_steam)
    if create_backup:
        sh_lines.append(f'STEAM_DIR={steam_expr}')
        sh_lines.append('if [ "$(uname -s)" = "Darwin" ] && [ ! -d "$STEAM_DIR" ]; then')
        sh_lines.append('  STEAM_DIR="$HOME/Library/Application Support/Steam"')
        sh_lines.append("fi")
        sh_lines.append('read -r -p "¿Hacer copia de seguridad y aplicar archivos a $STEAM_DIR? (s/N): " APPLY')
        sh_lines.append('if [[ "$APPLY" =~ ^[sSyY]$ ]]; then')
        seen_u: set[str] = set()
        for inv in sh_inv:
            key = f"{inv['app_id']}:{inv['target_dir']}"
            if key in seen_u:
                continue
            seen_u.add(key)
            src_expr = '"$HOME/"' + sh_quote(inv["target_dir"][2:]) if inv["target_dir"].startswith("~/") else sh_quote(inv["target_dir"])
            sh_lines.append(f'  GAME_DIR="$STEAM_DIR/steamapps/common/"{sh_quote(inv["installdir"])}')
            sh_lines.append(f'  SRC_DIR={src_expr}')
            sh_lines.append('  if [ -d "$GAME_DIR" ]; then')
            sh_lines.append('    BAK_DIR="${GAME_DIR}_backup_$(date +%Y%m%d_%H%M%S)"')
            sh_lines.append('    echo "[*] Moviendo versión actual a $BAK_DIR"')
            sh_lines.append('    mv "$GAME_DIR" "$BAK_DIR"')
            sh_lines.append("  fi")
            sh_lines.append('  mkdir -p "$GAME_DIR"')
            sh_lines.append('  cp -a "$SRC_DIR"/. "$GAME_DIR"/')
            sh_lines.append('  echo "[OK] Aplicado en $GAME_DIR"')
        sh_lines.append("fi")
        sh_lines.append("")

    if lock_acf:
        sh_lines.append(f'STEAM_DIR_LOCK={steam_expr}')
        sh_lines.append('if [ "$(uname -s)" = "Darwin" ] && [ ! -d "$STEAM_DIR_LOCK" ]; then')
        sh_lines.append('  STEAM_DIR_LOCK="$HOME/Library/Application Support/Steam"')
        sh_lines.append("fi")
        sh_lines.append('read -r -p "¿Bloquear appmanifest_*.acf como solo lectura? (s/N): " LOCK')
        sh_lines.append('if [[ "$LOCK" =~ ^[sSyY]$ ]]; then')
        for aid, _, _ in unique_apps:
            sh_lines.append(f'  ACF="$STEAM_DIR_LOCK/steamapps/appmanifest_{aid}.acf"')
            sh_lines.append('  if [ -f "$ACF" ]; then')
            sh_lines.append('    chmod 444 "$ACF"')
            sh_lines.append('    if [ "$(uname -s)" = "Darwin" ]; then chflags uchg "$ACF" 2>/dev/null || true; fi')
            sh_lines.append('    echo "[OK] Bloqueado: $ACF"')
            sh_lines.append("  else")
            sh_lines.append('    echo "[AVISO] No encontrado: $ACF"')
            sh_lines.append("  fi")
        sh_lines.append("fi")
        sh_lines.append("")

    sh_lines.append('echo "[LISTO] Proceso completado."')
    sh_script = "\n".join(sh_lines) + "\n"

    # === 4. UNDO / RESTORE SCRIPTS ===
    undo_bat_lines = [
        "@echo off",
        "setlocal EnableDelayedExpansion",
        "echo Desbloqueando archivos appmanifest_*.acf para permitir actualizaciones de Steam...",
    ]
    for aid, aname, _ in unique_apps:
        acf_path = f"{bat_safe(win_steam)}\\steamapps\\appmanifest_{aid}.acf"
        undo_bat_lines.append(f'set "ACF_FILE={acf_path}"')
        undo_bat_lines.append('if exist "!ACF_FILE!" (')
        undo_bat_lines.append('    attrib -R "!ACF_FILE!"')
        undo_bat_lines.append(f"    echo [OK] Desbloqueado: {bat_escape_text(aname)} ^({aid}^)")
        undo_bat_lines.append(") else (")
        undo_bat_lines.append("    echo [AVISO] No encontrado: !ACF_FILE!")
        undo_bat_lines.append(")")
    undo_bat_lines.extend(["echo.", "echo En Steam puedes hacer 'Verificar integridad de los archivos' para volver a la ultima version.", "pause"])
    undo_bat = "\r\n".join(undo_bat_lines) + "\r\n"

    undo_sh_lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f"STEAM_DIR={steam_expr}",
        'if [ "$(uname -s)" = "Darwin" ] && [ ! -d "$STEAM_DIR" ]; then',
        '  STEAM_DIR="$HOME/Library/Application Support/Steam"',
        "fi",
    ]
    for aid, aname, _ in unique_apps:
        undo_sh_lines.append(f'ACF="$STEAM_DIR/steamapps/appmanifest_{aid}.acf"')
        undo_sh_lines.append('if [ -f "$ACF" ]; then')
        undo_sh_lines.append('  if [ "$(uname -s)" = "Darwin" ]; then chflags nouchg "$ACF" 2>/dev/null || true; fi')
        undo_sh_lines.append('  chmod 644 "$ACF"')
        undo_sh_lines.append(f'  echo "[OK] Desbloqueado: {aname} ({aid})"')
        undo_sh_lines.append("else")
        undo_sh_lines.append('  echo "[AVISO] No encontrado: $ACF"')
        undo_sh_lines.append("fi")
    undo_sh = "\n".join(undo_sh_lines) + "\n"

    total_dl = sum(x["download_bytes"] for x in items)
    total_sz = sum(x["size_bytes"] for x in items)

    return {
        "empty": False,
        "quick_cli": quick_cli,
        "steam_console": steam_console,
        "bat": bat_script,
        "ps1": ps1_script,
        "sh": sh_script,
        "undo_bat": undo_bat,
        "undo_sh": undo_sh,
        "filelist": filelist_content,
        "warnings": warnings,
        "invocations": quick_inv,
        "totals": {
            "count": len(items),
            "apps": len(unique_apps),
            "download_bytes": total_dl,
            "size_bytes": total_sz,
        },
    }


def parse_vdf_acf(text: str) -> dict[str, Any]:
    """Analizador ligero y seguro de archivos Valve KeyValues (.acf / .vdf)."""
    token_re = re.compile(r'"((?:[^"\\]|\\.)*)"|(\{)|(\})')
    tokens = [m.group(1) if m.group(1) is not None else (m.group(2) or m.group(3)) for m in token_re.finditer(text or "")]

    idx = 0
    n = len(tokens)

    def parse_block() -> dict[str, Any]:
        nonlocal idx
        obj: dict[str, Any] = {}
        while idx < n:
            tok = tokens[idx]
            if tok == "}":
                idx += 1
                return obj
            if tok == "{":
                idx += 1
                continue
            key = tok
            idx += 1
            if idx >= n:
                break
            nxt = tokens[idx]
            if nxt == "{":
                idx += 1
                obj[key] = parse_block()
            elif nxt == "}":
                break
            else:
                obj[key] = nxt
                idx += 1
        return obj

    parsed = parse_block()
    root = parsed.get("AppState") if isinstance(parsed.get("AppState"), dict) else parsed

    appid = str(root.get("appid") or root.get("AppID") or "")
    name = str(root.get("name") or "")
    installdir = str(root.get("installdir") or "")
    state_flags = str(root.get("StateFlags") or "")
    buildid = str(root.get("buildid") or "")
    last_updated = str(root.get("LastUpdated") or root.get("lastupdated") or "")
    size_on_disk = str(root.get("SizeOnDisk") or "")
    auto_update = str(root.get("AutoUpdateBehavior") or "0")
    user_config = root.get("UserConfig") if isinstance(root.get("UserConfig"), dict) else {}
    betakey = str(user_config.get("betakey") or user_config.get("BetaKey") or "")

    mounted_raw = root.get("MountedDepots") if isinstance(root.get("MountedDepots"), dict) else {}
    mounted = [{"depot_id": str(k), "manifest_id": str(v)} for k, v in mounted_raw.items() if isinstance(v, str)]

    # Interpretación de StateFlags comunes en Steam
    state_int = int(state_flags) if state_flags.isdigit() else -1
    if state_int == 4:
        state_desc = "Instalado y actualizado (listo para bloquear como solo lectura)"
        state_level = "ok"
    elif state_int > 0 and (state_int & 2 or state_int & 1024 or state_int & 512):
        state_desc = "Actualización pendiente o descarga activa — pon StateFlags en \"4\" antes de bloquear"
        state_level = "warn"
    elif state_int > 0:
        state_desc = f"Estado compuesto ({state_int}) — revisa que el juego no esté actualizándose"
        state_level = "warn"
    else:
        state_desc = "No detectado"
        state_level = "muted"

    auto_map = {
        "0": ("Actualizar automáticamente siempre (recomendado cambiar a 1)", "warn"),
        "1": ("Actualizar solo al iniciar el juego (óptimo para downgrade)", "ok"),
        "2": ("Prioridad alta de actualización (cámbialo a 1)", "warn"),
    }
    auto_desc, auto_level = auto_map.get(auto_update, (f"Valor {auto_update}", "muted"))

    # Generar versión parcheada segura de AutoUpdateBehavior=1 y StateFlags=4
    patched = text or ""
    if '"AutoUpdateBehavior"' in patched:
        patched = re.sub(r'("AutoUpdateBehavior"\s+)"[^"]*"', r'\1"1"', patched)
    if '"StateFlags"' in patched and state_int != 4 and state_int != -1:
        patched = re.sub(r'("StateFlags"\s+)"[^"]*"', r'\1"4"', patched)

    return {
        "valid": bool(appid or name or mounted),
        "appid": appid,
        "name": name,
        "installdir": installdir,
        "buildid": buildid,
        "last_updated": int(last_updated) if last_updated.isdigit() else None,
        "size_on_disk": int(size_on_disk) if size_on_disk.isdigit() else None,
        "state_flags": state_flags,
        "state_desc": state_desc,
        "state_level": state_level,
        "auto_update": auto_update,
        "auto_desc": auto_desc,
        "auto_level": auto_level,
        "betakey": betakey,
        "mounted_depots": mounted,
        "patched_acf": patched,
        "lock_commands": {
            "windows_cmd": f'attrib +R "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_{appid or "APPID"}.acf"',
            "windows_ps": f'Set-ItemProperty -Path "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_{appid or "APPID"}.acf" -Name IsReadOnly -Value $true',
            "linux_deck": f'chmod 444 ~/.local/share/Steam/steamapps/appmanifest_{appid or "APPID"}.acf',
            "linux_immutable": f'sudo chattr +i ~/.local/share/Steam/steamapps/appmanifest_{appid or "APPID"}.acf',
            "macos": f'chmod 444 "$HOME/Library/Application Support/Steam/steamapps/appmanifest_{appid or "APPID"}.acf" && chflags uchg "$HOME/Library/Application Support/Steam/steamapps/appmanifest_{appid or "APPID"}.acf"',
        },
        "unlock_commands": {
            "windows_cmd": f'attrib -R "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_{appid or "APPID"}.acf"',
            "windows_ps": f'Set-ItemProperty -Path "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_{appid or "APPID"}.acf" -Name IsReadOnly -Value $false',
            "linux_deck": f'chmod 644 ~/.local/share/Steam/steamapps/appmanifest_{appid or "APPID"}.acf',
            "linux_immutable": f'sudo chattr -i ~/.local/share/Steam/steamapps/appmanifest_{appid or "APPID"}.acf',
            "macos": f'chflags nouchg "$HOME/Library/Application Support/Steam/steamapps/appmanifest_{appid or "APPID"}.acf" && chmod 644 "$HOME/Library/Application Support/Steam/steamapps/appmanifest_{appid or "APPID"}.acf"',
        },
    }
