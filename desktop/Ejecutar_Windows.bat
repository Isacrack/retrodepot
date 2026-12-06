@echo off
setlocal
title RetroDepot Desktop - Consola de control
cd /d "%~dp0"

echo ============================================================
echo   RetroDepot Desktop - Versiones anteriores de Steam
echo   Carpeta: %~dp0
echo ============================================================
echo.

if not exist "%~dp0retrodepot_desktop.py" goto :missing_files

echo [*] Buscando Python 3.9+ instalado...
call :find_python
if not defined PY_EXE call :install_python_prompt
if not defined PY_EXE goto :done_error

echo [OK] Python detectado: %PY_EXE% %PY_ARGS%

if "%PY_ARGS%"=="" (
    "%PY_EXE%" -c "import tkinter" >nul 2>&1
) else (
    "%PY_EXE%" %PY_ARGS% -c "import tkinter" >nul 2>&1
)
if errorlevel 1 goto :no_tkinter

echo [*] Abriendo RetroDepot Desktop...
echo     Manten esta consola abierta mientras usas la app.
echo     Si ocurre algun error aparecera aqui abajo.
echo.

set "PYTHONUTF8=1"
if "%PY_ARGS%"=="" (
    "%PY_EXE%" -u "%~dp0retrodepot_desktop.py"
) else (
    "%PY_EXE%" %PY_ARGS% -u "%~dp0retrodepot_desktop.py"
)
set "RC=%errorlevel%"

echo.
if not "%RC%"=="0" (
    echo [ERROR] RetroDepot Desktop se cerro con codigo de error %RC%.
    echo         Revisa el mensaje anterior.
) else (
    echo [INFO] RetroDepot Desktop cerrado correctamente.
)
echo.
pause
exit /b %RC%

:no_tkinter
echo.
echo [ERROR] Tu instalacion de Python no incluye Tkinter para ventanas nativas.
if not exist "%~dp0..\Iniciar_Web_Windows.bat" goto :no_tkinter_manual
echo         Puedes abrir la version Web local en tu navegador sin Tkinter.
echo.
set "RUN_WEB="
set /p RUN_WEB="Abrir RetroDepot Web ahora? [S/N]: "
if /I not "%RUN_WEB%"=="S" goto :done_error
call "%~dp0..\Iniciar_Web_Windows.bat"
exit /b %errorlevel%

:no_tkinter_manual
echo         Reinstala Python desde https://www.python.org/downloads/ marcando "tcl/tk and IDLE".
goto :done_error

:missing_files
echo [ERROR] No se encuentra "retrodepot_desktop.py" en esta carpeta.
echo.
echo Si has abierto este archivo DESDE DENTRO del .ZIP sin descomprimir:
echo   1. Cierra esta ventana.
echo   2. Haz clic derecho en el archivo .zip -^> "Extraer todo...".
echo   3. Entra en la carpeta extraida y abre Ejecutar_Windows.bat.
echo.
pause
exit /b 1

:done_error
echo.
pause
exit /b 1

:: ============================================================
:: Subrutina :find_python - busca Python 3.9+ REAL
:: Ignora el alias falso de Microsoft Store en WindowsApps
:: ============================================================
:find_python
set "PY_EXE="
set "PY_ARGS="

for /f "delims=" %%P in ('where py 2^>nul') do call :test_py "%%~P" "-3"
if defined PY_EXE exit /b 0

for /f "delims=" %%P in ('where python 2^>nul') do call :test_py "%%~P" ""
if defined PY_EXE exit /b 0

for /f "delims=" %%P in ('where python3 2^>nul') do call :test_py "%%~P" ""
if defined PY_EXE exit /b 0

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :test_py "%%~D\python.exe" ""
if defined PY_EXE exit /b 0

for /d %%D in ("C:\Python3*") do call :test_py "%%~D\python.exe" ""
if defined PY_EXE exit /b 0

for /d %%D in ("%ProgramFiles%\Python3*") do call :test_py "%%~D\python.exe" ""
if defined PY_EXE exit /b 0

for /d %%D in ("%ProgramFiles(x86)%\Python3*") do call :test_py "%%~D\python.exe" ""
exit /b 0

:test_py
if defined PY_EXE exit /b 0
set "CAND=%~1"
set "CARG=%~2"
if not exist "%CAND%" exit /b 0
echo "%CAND%" | find /i "WindowsApps" >nul 2>&1
if not errorlevel 1 exit /b 0
if "%CARG%"=="" (
    "%CAND%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
) else (
    "%CAND%" %CARG% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
)
if not errorlevel 1 (
    set "PY_EXE=%CAND%"
    set "PY_ARGS=%CARG%"
)
exit /b 0

:install_python_prompt
echo.
echo [AVISO] No se detecto Python 3.9+ real instalado en este PC.
echo         Windows 10/11 incluye un acceso falso en WindowsApps que cierra
echo         el CMD al instante sin hacer nada cuando Python no esta instalado.
echo.
where winget >nul 2>&1
if errorlevel 1 goto :manual_python
set "INST_PY="
set /p INST_PY="Quieres instalar Python 3.12 oficial automaticamente con winget? [S/N]: "
if /I not "%INST_PY%"=="S" goto :manual_python
echo.
echo [*] Instalando Python 3.12 oficial... Espera unos segundos a que termine.
winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
echo.
call :find_python
if defined PY_EXE exit /b 0

:manual_python
echo.
echo ============================================================
echo   Como instalar Python en 1 minuto:
echo   1. Abre: https://www.python.org/downloads/
echo   2. Descarga e instala Python 3.12 o superior.
echo   3. MUY IMPORTANTE: marca "Add python.exe to PATH".
echo   4. Vuelve a hacer doble clic en este archivo .bat.
echo ============================================================
echo.
set "OPEN_DL="
set /p OPEN_DL="Abrir la pagina oficial de descarga de Python en tu navegador? [S/N]: "
if /I "%OPEN_DL%"=="S" start "" "https://www.python.org/downloads/"
exit /b 1
