# RetroDepot Desktop

Aplicación de escritorio (Windows, Linux, Steam Deck y macOS) para **descargar y gestionar versiones anteriores de juegos de Steam de tu propiedad**, usando exclusivamente canales oficiales:

- **SteamRE/DepotDownloader** (cliente de código abierto que se autentica directamente con Valve, admite inicio de sesión por código QR `-qr` sin escribir contraseña, barra de progreso y verificación de archivos).
- **Consola oficial de Steam** (`steam://open/console` + `download_depot`).

> **Aviso legal:** RetroDepot **no** descarga juegos pirateados, **no** salta el DRM de Steam y **requiere que tu cuenta posea la licencia del juego**. Ninguna contraseña se almacena ni se envía a terceros.

## Requisitos

- **Python 3.9 o superior** (sin dependencias externas: usa solo la biblioteca estándar + `tkinter`).
  - En Windows/macOS viene incluido al instalar Python desde [python.org](https://www.python.org/downloads/).
  - En Debian/Ubuntu: `sudo apt install python3-tk`
  - En Arch / SteamOS: `python-tk` (ya suele incluirse con `tk`).

## Cómo ejecutarlo

- **Windows:** doble clic en `Ejecutar_Windows.bat` (o `python retrodepot_desktop.py`).
- **Linux / Steam Deck / macOS:**
  ```bash
  chmod +x ejecutar_linux_mac.sh
  ./ejecutar_linux_mac.sh
  ```

## Funciones incluidas

1. **Buscador y visor de Depots:** busca por nombre, URL de Steam o **AppID numérico** (también funciona con juegos retirados de la tienda si los tienes en tu biblioteca).
2. **Ramas legadas reales:** lista las ramas anteriores que el desarrollador mantiene en Steam con sus `ManifestID` exactos y tamaños de descarga.
3. **Manifests históricos vía SteamDB:** enlace directo al historial de cada depot y edición rápida con doble clic.
4. **Instalador oficial de DepotDownloader:** descarga con un clic el binario oficial desde `github.com/SteamRE/DepotDownloader`.
5. **Ejecución en terminal interactiva:** lanza la descarga con QR (`-qr`) o usuario interactivo y permite exportar scripts `.bat` / `.sh`.
6. **Detección de Steam local y bloqueo `.acf`:** lee `libraryfolders.vdf` y tus `appmanifest_*.acf` para bloquearlos como **solo lectura** (evitando que Steam vuelva a actualizar el juego) y hacer copia de seguridad de la carpeta actual antes de sustituir archivos.
