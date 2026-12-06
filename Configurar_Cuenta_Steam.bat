@echo off
setlocal EnableDelayedExpansion
title RetroDepot - Configurar cuenta Steam guardada
set "OUT_BASE=C:\Games\RetroDepot"
set "CFG_FILE=!OUT_BASE!\cuenta_steam.cfg"
set "DD_DIR=!OUT_BASE!\depotdownloader_bin"
set "DD_BIN=!DD_DIR!\DepotDownloader.exe"
set "DD_URL=https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_3.4.0/DepotDownloader-windows-x64.zip"
if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1

:menu
cls
call :load_cfg
echo ============================================================
echo   RetroDepot - Cuenta Steam guardada ^(sin repetir QR^)
echo ============================================================
echo.
echo   Carpeta base : !OUT_BASE!
echo   Archivo cfg  : !CFG_FILE!
if defined STEAM_USER (
    echo   Usuario      : !STEAM_USER!
) else (
    echo   Usuario      : ^(no configurado todavia^)
)
if "!SESSION_SAVED!"=="1" (
    echo   Estado token : ACTIVO - no pedira QR en proximas descargas
) else (
    echo   Estado token : PENDIENTE - pedira QR solo la primera vez
)
echo.
echo   SEGURIDAD: En cuenta_steam.cfg SOLO se guarda tu nombre de
echo   usuario. NUNCA se guarda tu contrasena. El token oficial
echo   revocable lo gestiona DepotDownloader ^(account.config^).
echo.
echo   [1] Guardar usuario y vincular con QR AHORA ^(recomendado^)
echo   [2] Guardar solo usuario en cuenta_steam.cfg ^(QR al descargar^)
echo   [3] Abrir cuenta_steam.cfg en el Bloc de notas
echo   [4] Cerrar sesion local ^(borrar cuenta_steam.cfg y tokens^)
echo   [5] Abrir carpeta !OUT_BASE! en el Explorador
echo   [6] Salir
echo.
set "OPT="
set /p OPT="Elige una opcion [1-6]: "
if "!OPT!"=="1" goto opt_qr_now
if "!OPT!"=="2" goto opt_user_only
if "!OPT!"=="3" goto opt_open_cfg
if "!OPT!"=="4" goto opt_logout
if "!OPT!"=="5" goto opt_open_dir
if "!OPT!"=="6" goto done
goto menu

:opt_user_only
echo.
call :ask_user
if not defined STEAM_USER goto menu
call :save_cfg 0
echo.
echo [OK] Guardado !CFG_FILE! con usuario: !STEAM_USER!
echo En tu proxima descarga escanearas el QR UNA sola vez y quedara guardado.
echo.
pause
goto menu

:opt_qr_now
echo.
call :ask_user
if not defined STEAM_USER goto menu
call :ensure_dd
if not exist "!DD_BIN!" goto dd_fail
call :save_cfg 0
echo.
echo Escribe el AppID de un juego que tengas en Steam para comprobar
echo ^(ej. 945360 para Among Us, 105600 para Terraria^) o pulsa Enter
echo para usar 228980 ^(Steamworks Redist, no descarga archivos^):
set "TEST_APP="
set /p TEST_APP="AppID de prueba [228980]: "
if not defined TEST_APP set "TEST_APP=228980"
set "TEST_APP=!TEST_APP: =!"
for /f "delims=0123456789" %%X in ("!TEST_APP!") do set "TEST_APP=228980"
echo.
echo [*] Escanea el codigo QR con la app movil oficial de Steam...
echo     ^(Solo lee el manifiesto, no descarga el juego^).
echo.
"!DD_BIN!" -app !TEST_APP! -manifest-only -qr -remember-password
set "QR_RC=!errorlevel!"
echo.
call :save_cfg 1
if "!QR_RC!"=="0" goto qr_ok
echo [AVISO] DepotDownloader devolvio codigo !QR_RC!.
echo Si llegaste a aprobar el QR en el movil y salio 'Got session token',
echo el token ya quedo guardado. Si cancelaste el QR, elige [1] otra vez.
echo.
pause
goto menu

:qr_ok
echo [OK] Sesion vinculada y guardada en !CFG_FILE!
echo A partir de ahora los scripts de RetroDepot usaran tu cuenta sin QR.
echo.
pause
goto menu

:dd_fail
echo.
echo [ERROR] No se pudo descargar DepotDownloader.exe en !DD_DIR!
echo Descargalo manualmente desde: https://github.com/SteamRE/DepotDownloader/releases/tag/DepotDownloader_3.4.0
echo.
pause
goto menu

:opt_open_cfg
if not exist "!CFG_FILE!" call :save_cfg 0
start "" notepad.exe "!CFG_FILE!"
goto menu

:opt_logout
echo.
set "CONF="
set /p CONF="Seguro que quieres borrar cuenta_steam.cfg y el token local? [S/N]: "
if /I not "!CONF!"=="S" goto menu
if exist "!CFG_FILE!" del /f /q "!CFG_FILE!" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "$base = Join-Path $env:LOCALAPPDATA 'IsolatedStorage'; if (Test-Path $base) { Get-ChildItem -Path $base -Recurse -Filter 'account.config' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue }"
set "STEAM_USER="
set "SESSION_SAVED=0"
echo [OK] Sesion local eliminada.
echo Para revocar tambien en los servidores de Valve: Steam ^> Seguridad ^> Desautorizar dispositivos.
echo.
pause
goto menu

:opt_open_dir
if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1
start "" explorer.exe "!OUT_BASE!"
goto menu

:load_cfg
set "STEAM_USER="
set "SESSION_SAVED=0"
if not exist "!CFG_FILE!" exit /b 0
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("!CFG_FILE!") do (
    if /I "%%~A"=="STEAM_USER" set "STEAM_USER=%%~B"
    if /I "%%~A"=="SESSION_SAVED" set "SESSION_SAVED=%%~B"
)
exit /b 0

:ask_user
echo Escribe tu NOMBRE DE USUARIO de Steam ^(el de iniciar sesion^).
echo IMPORTANTE: NO es tu apodo de perfil ni tu correo electronico.
echo Lo puedes ver en Steam arriba a la derecha ^> Detalles de la cuenta.
set "RAW_USER="
set /p RAW_USER="Usuario Steam (en minusculas): "
if not defined RAW_USER exit /b 0
set "RAW_USER=!RAW_USER: =!"
set "RAW_USER=!RAW_USER:"=!"
for %%L in (a b c d e f g h i j k l m n o p q r s t u v w x y z) do set "RAW_USER=!RAW_USER:%%L=%%L!"
if defined RAW_USER set "STEAM_USER=!RAW_USER!"
exit /b 0

:save_cfg
set "SAV_FLAG=%~1"
if not defined SAV_FLAG set "SAV_FLAG=0"
if not exist "!OUT_BASE!" mkdir "!OUT_BASE!" >nul 2>&1
> "!CFG_FILE!" echo # RetroDepot - Cuenta Steam guardada ^(sin contrasena^)
>> "!CFG_FILE!" echo # El token oficial revocable lo guarda DepotDownloader en Windows ^(IsolatedStorage / account.config^).
>> "!CFG_FILE!" echo # NO escribas tu contrasena de Steam en este archivo.
>> "!CFG_FILE!" echo # Para cambiar de cuenta o volver a escanear QR, borra este archivo o abre Configurar_Cuenta_Steam.bat.
>> "!CFG_FILE!" echo STEAM_USER=!STEAM_USER!
>> "!CFG_FILE!" echo SESSION_SAVED=!SAV_FLAG!
>> "!CFG_FILE!" echo DD_BIN=!DD_BIN!
set "SESSION_SAVED=!SAV_FLAG!"
exit /b 0

:ensure_dd
if exist "!DD_BIN!" exit /b 0
echo [*] Descargando DepotDownloader oficial DepotDownloader_3.4.0 en !DD_DIR!...
if not exist "!DD_DIR!" mkdir "!DD_DIR!" >nul 2>&1
set "DD_ZIP=!OUT_BASE!\dd_tmp.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -Uri $env:DD_URL -OutFile $env:DD_ZIP -UseBasicParsing; Expand-Archive -Path $env:DD_ZIP -DestinationPath $env:DD_DIR -Force; Remove-Item $env:DD_ZIP -Force -ErrorAction SilentlyContinue"
exit /b 0

:done
endlocal
exit /b 0
