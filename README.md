# RetroDepot

Suite en español (App Web local + App de Escritorio Tkinter, **cero dependencias externas**) para descargar, gestionar y proteger **versiones anteriores (*downgrades*) y juegos retirados (*delisted*) de Steam que ya posees en tu cuenta**.

> **Uso 100 % oficial y legítimo:** utiliza únicamente [`SteamRE/DepotDownloader`](https://github.com/SteamRE/DepotDownloader) y la consola oficial de Steam (`download_depot`). **Nunca** guarda contraseñas en texto plano ni elude DRM.

## Descarga rápida (Releases — un solo archivo)

En la pestaña **Releases** del repositorio encontrarás los ejecutables independientes (no necesitas instalar Python) con formato **`RetroDepot-<version>-<SO>`**:

- **`RetroDepot-v1.0.1-Windows.exe`** — Windows 10/11 (x64). Haz doble clic y se abrirá RetroDepot en tu navegador.
- **`RetroDepot-v1.0.1-Linux`** — Linux / Steam Deck (x86_64):
  ```bash
  chmod +x RetroDepot-v1.0.1-Linux
  ./RetroDepot-v1.0.1-Linux
  ```

### Opciones útiles del ejecutable
```text
--desktop      Abre la interfaz nativa Tkinter en lugar de la web
--port 8080    Fuerza un puerto HTTP concreto (por defecto 8000, fallback 8000..8020)
--host 0.0.0.0 Escucha en la red local
--no-browser   Inicia el servidor sin abrir el navegador
--portable     Guarda la base de datos SQLite junto al ejecutable
--version      Muestra la versión
```

## Características principales

- **Mi Biblioteca Steam:**
  - Auto-detección local de tus bibliotecas de Steam (Registro de Windows, `libraryfolders.vdf`, `appmanifest_*.acf` y opcionalmente historial en `localconfig.vdf`).
  - Subida/arrastre desde el navegador (carpeta `steamapps`, `.vdf`, `.acf`, JSON, XML — procesado localmente).
  - Sincronización opcional de **todos** tus juegos comprados vía Steam Web API oficial (sin guardar la API key).
  - Etiquetas `✓ Instalado` / `✓ Mío` y filtro `Solo mis juegos` en todo el catálogo, más bloqueo `.acf` en 1 clic.
- **Cuenta guardada sin repetir QR (`C:\Games\RetroDepot\cuenta_steam.cfg`):**
  - Guarda solo tu nombre de usuario en minúsculas y comparte un único `DepotDownloader.exe` en `depotdownloader_bin\` para reutilizar el *refresh token* oficial revocable de Valve. **Jamás guarda contraseñas.**
  - Incluye el asistente interactivo **`Configurar_Cuenta_Steam.bat`**.
- **Catálogo masivo verificado:**
  - **204.134** juegos reales de Steam indexados (`steam_games_index.tsv.gz`).
  - **1.126** apps con versiones históricas precargadas (**2.795** versiones · **7.420** manifiestos), incluyendo **Among Us (`103` versiones, `v2021.6.30s`)** y **Terraria (`19` versiones, `v1.4.5.1`)**.
  - **8** códigos beta oficiales publicados por desarrolladores.
- **Guía interactiva integrada** para encontrar e importar cualquier versión no listada desde SteamDB (con importador en lote compatible con tablas copiadas directamente de SteamDB).
- **Protección ACF (`appmanifest_*.acf`):** analizador VDF y bloqueo en solo lectura para evitar que Steam vuelva a actualizar tu juego.

## Ejecutar desde código fuente (Python 3.9+)

- **Windows (Web):** doble clic en `Iniciar_Web_Windows.bat`
- **Windows (Escritorio Tkinter):** doble clic en `desktop/Ejecutar_Windows.bat`
- **Linux / Steam Deck / macOS:** `./iniciar_web_linux_mac.sh` o `python3 server.py`

## Compilar ejecutables (Releases automáticas)

El workflow `.github/workflows/release.yml` compila automáticamente **`Windows.exe`** y **`Linux`** con PyInstaller al publicar un tag (`git tag v1.0.0 && git push origin v1.0.0`) o al pulsar **Actions → Run workflow**.

En Windows también puedes compilar localmente con doble clic en `build_windows_exe.bat`.
