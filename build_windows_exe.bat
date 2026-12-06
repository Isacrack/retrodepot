@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title RetroDepot - Compilar Windows.exe

echo ========================================================
echo   RetroDepot - Compilador de ejecutable Windows.exe
echo ========================================================
echo.

set "PY_CMD="
for /f "delims=" %%P in ('where py 2^>nul') do (
    echo %%P | findstr /i "WindowsApps" >nul
    if errorlevel 1 if not defined PY_CMD set "PY_CMD=py -3"
)
if defined PY_CMD goto found_py
for /f "delims=" %%P in ('where python 2^>nul') do (
    echo %%P | findstr /i "WindowsApps" >nul
    if errorlevel 1 if not defined PY_CMD set "PY_CMD=%%P"
)
if defined PY_CMD goto found_py
echo [ERROR] No se encontro Python 3 instalado en este equipo.
echo Instala Python 3 desde https://www.python.org/downloads/ y marca Add to PATH.
echo.
pause
exit /b 1

:found_py
echo [1/3] Usando Python: !PY_CMD!
echo [2/3] Instalando/actualizando PyInstaller...
!PY_CMD! -m pip install --upgrade pyinstaller
if errorlevel 1 goto build_fail

echo [3/3] Compilando Windows.exe en un solo archivo...
!PY_CMD! -m PyInstaller --onefile --clean --noconfirm --name Windows ^
  --hidden-import server ^
  --hidden-import script_gen ^
  --hidden-import tkinter ^
  --hidden-import tkinter.ttk ^
  --add-data "public;public" ^
  --add-data "desktop;desktop" ^
  --add-data "manifests_catalog.json;." ^
  --add-data "beta_codes_catalog.json;." ^
  --add-data "steam_games_index.tsv.gz;." ^
  --add-data "Configurar_Cuenta_Steam.bat;." ^
  --add-data "Iniciar_Web_Windows.bat;." ^
  --add-data "iniciar_web_linux_mac.sh;." ^
  --add-data "README.md;." ^
  retrodepot_app.py
if errorlevel 1 goto build_fail

echo.
echo [OK] Ejecutable generado correctamente:
echo      %~dp0dist\Windows.exe
echo.
pause
exit /b 0

:build_fail
echo.
echo [ERROR] Fallo la compilacion. Revisa los mensajes anteriores.
echo.
pause
exit /b 1
