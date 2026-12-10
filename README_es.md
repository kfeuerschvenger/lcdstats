<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/banner-dark.svg">
    <img src="docs/assets/brand/banner-light.svg" alt="lcdstats: un pato con casco y gafas oscuras supervisando una pantalla LCD diminuta" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/kfeuerschvenger/lcdstats/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/kfeuerschvenger/lcdstats/ci.yml?branch=main&style=flat-square&label=CI" alt="Estado de CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FFD23F?style=flat-square" alt="Licencia MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 o superior">
  <img src="https://img.shields.io/badge/raspberry%20pi-5-C51A4A?style=flat-square&logo=raspberrypi&logoColor=white" alt="Raspberry Pi 5">
  <img src="https://img.shields.io/badge/esp32--c3-wifi-E7352C?style=flat-square&logo=espressif&logoColor=white" alt="ESP32-C3">
</p>

<p align="center"><a href="README.md">English</a> · <b>Español</b></p>

<p align="center">
  <a href="docs/assets/screens/hero.mp4">
    <img src="docs/assets/screens/hero.gif" alt="Las cuatro pantallas rotando en el LCD: sistema, clima, Docker y el pato bailando, con el anillo de pulsación larga llenándose al final" width="100%">
  </a>
</p>

**Los signos vitales de tu Pi en una pantalla de 128x128, supervisados por un pato.**

lcdstats convierte un LCD diminuto de 1,44 pulgadas en la oficina de obra de tu Raspberry Pi: CPU, temperatura, memoria, disco, direcciones, clima y contenedores en ejecución, con un botón para pasar de una pantalla a otra. Son 16.384 píxeles, y todos están en nómina.

El capataz es un pato con casco y gafas oscuras que se toma muy en serio el parte diario. Inspecciona la Pi cada segundo, anota las cifras en pantalla y baila un poco en la cuarta pantalla cuando termina la inspección. Un cuac, con moderación.

## El parte diario

Cuatro pantallas y un botón. Una pulsación corta pasa a la siguiente, una pulsación larga (3 segundos) apaga la pantalla, y el anillo en pantalla se llena para avisar de que el capataz te escuchó. Las imágenes de abajo las genera el código real con datos simulados.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/screens/system-framed.png" alt="Pantalla de sistema: temperatura, memoria, disco, CPU, direcciones y tiempo activo" width="300"><br>
      <b>Sistema</b><br>
      Temperatura, memoria, disco, CPU, las dos direcciones IP y el tiempo activo, con color según cuánto preocupa al capataz.
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/screens/weather-framed.png" alt="Pantalla de clima: condiciones actuales con una cuenta regresiva de actualización" width="300"><br>
      <b>Clima</b><br>
      Condiciones actuales desde WeatherAPI.com, con una cuenta regresiva hasta la próxima actualización. Usa tu propia clave gratuita.
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/screens/docker-framed.png" alt="Pantalla de Docker: contenedores en ejecución con su tiempo activo" width="300"><br>
      <b>Docker</b><br>
      Los contenedores en ejecución y cuánto lleva cada uno de turno, paginados cuando hay más de cinco.
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/screens/duck-framed.png" alt="Cuarta pantalla: el pato con casco a mitad de baile" width="300"><br>
      <b>El pato</b><br>
      Un espacio para animaciones del capataz. Se reemplaza por cualquier GIF con una sola variable.
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/photos/device-stats.jpg" alt="El montaje terminado dentro de su caja impresa en 3D mostrando la pantalla de sistema" width="420">
  <br>
  <sub>El aparato real, dentro de la caja impresa en 3D (<a href="#la-caja">detalles abajo</a>).</sub>
</p>

## Qué lo hace especial

- **Dos formas de encender el panel.** Conecta el ILI9163 directo a la Pi por SPI, o deja que la Pi envíe los cuadros por Wi-Fi a un ESP32-C3 que maneja el mismo panel. Un tercer modo, una ventana de escritorio, sirve para desarrollar.
- **Un driver ILI9163 escrito a mano.** No encontré un driver de CPython mantenido para este panel que funcione en una Pi mediante `spidev`, así que [`devices/ILI9163.py`](devices/ILI9163.py) está escrito para este proyecto. Envía un cuadro completo en una sola transferencia SPI y se recupera de errores del bus con espera creciente. Ver [HARDWARE.md](docs/HARDWARE.md#the-ili9163-driver).
- **La pantalla nunca espera a la red.** Los proveedores consultan en hilos de fondo y publican instantáneas inmutables, así que dibujar nunca se bloquea. Los cuadros se guardan en caché y los drivers omiten los idénticos.
- **Modo demo de fábrica.** En Windows y macOS todos los proveedores son simulados, así que puedes ver las cuatro pantallas sin ningún hardware.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "secondaryColor": "#0E1116", "tertiaryColor": "#FFFFFF", "fontFamily": "monospace"}}}%%
flowchart LR
    APP["lcdstats<br/>Python, 30 FPS"]:::app
    APP -->|"SPI, 30 MHz"| LCD1["Panel ILI9163<br/>conectado a la Pi"]:::lcd
    APP -->|"TCP 8080, RGB565"| ESP["ESP32-C3<br/>por Wi-Fi"]:::esp
    ESP -->|"SPI, 30 MHz"| LCD2["Panel ILI9163"]:::lcd
    APP -->|"en el proceso"| WIN["Ventana Tk<br/>para desarrollo"]:::win

    classDef app fill:#FF8C1A,stroke:#0E1116,color:#0E1116
    classDef lcd fill:#0E1116,stroke:#39FF6A,color:#39FF6A
    classDef esp fill:#FFD23F,stroke:#0E1116,color:#0E1116
    classDef win fill:#2196F3,stroke:#0E1116,color:#FFFFFF
```

## Bajo el capó

Los proveedores (métricas, clima, contenedores) corren en sus propios hilos y publican instantáneas congeladas. Las cuatro pantallas solo leen esas instantáneas, `compose_frame` las convierte en una imagen RGB, y un driver de dispositivo la empaqueta a RGB565 y la envía. La misma ruta de composición la usan el bucle principal, las pruebas y la herramienta de capturas, así que lo que se prueba es lo que se muestra. El recorrido completo está en [ARCHITECTURE.md](docs/ARCHITECTURE.md).

<p>
  <img src="https://skillicons.dev/icons?i=python" alt="Python" title="Python" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=raspberrypi" alt="Raspberry Pi" title="Raspberry Pi" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=arduino" alt="Arduino" title="Arduino" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=docker" alt="Docker" title="Docker" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=githubactions" alt="GitHub Actions" title="GitHub Actions" width="48">
</p>

## Inicio rápido

Elige un camino: una ventana de escritorio sin hardware, un ESP32-C3 por Wi-Fi, o un panel conectado directo a la Pi por SPI. La demo en ventana muestra datos simulados. Los dos caminos con Docker muestran las métricas y los contenedores reales de la Pi porque incluyen `docker-compose.pi.yml`.

### Sin hardware: ventana de escritorio

Datos simulados, nada que cablear. Linux y macOS (bash). Requisito previo: `sudo apt install python3-venv python3-tk` en Debian y Ubuntu, `brew install python-tk` para Python de Homebrew en macOS, y los paquetes de Tk y venv de tu distribución en el resto.

```bash
git clone https://github.com/kfeuerschvenger/lcdstats.git
cd lcdstats
python3 -m venv .venv
.venv/bin/pip install -r requirements-windows.txt
LCDSTATS_DEMO=true .venv/bin/python stats.py --display window
```

Windows (PowerShell). Los datos simulados son el valor por defecto en Windows, así que no hace falta ninguna variable:

```powershell
git clone https://github.com/kfeuerschvenger/lcdstats.git
cd lcdstats
python -m venv .venv
.venv\Scripts\pip install -r requirements-windows.txt
.venv\Scripts\python stats.py --display window
```

`requirements-windows.txt` es el conjunto de dependencias de escritorio para cualquier sistema operativo: no incluye drivers de hardware. La barra espaciadora es el botón. En macOS los datos simulados también son el valor por defecto, así que `LCDSTATS_DEMO=true` es opcional ahí.

### ESP32-C3 por Wi-Fi

Necesitas una Pi con Docker y Docker Compose v2, y un ESP32-C3 con el firmware de [`esp32_display_server/`](esp32_display_server/) (ver [HARDWARE.md](docs/HARDWARE.md#esp32-c3-firmware)). Clona el repositorio y luego escribe `ESP32_HOST=<esp32-address>` en un archivo `.env` junto a `docker-compose.yml`:

```bash
git clone https://github.com/kfeuerschvenger/lcdstats.git && cd lcdstats
# crea aquí el .env con ESP32_HOST=<esp32-address>
docker compose -f docker-compose.yml -f docker-compose.pi.yml up -d
docker compose logs -f
```

Esto muestra las métricas y los contenedores reales de la Pi. Quita `-f docker-compose.pi.yml` para usar datos simulados. Si la pantalla de Docker muestra un error, define `DOCKER_GID` con el grupo docker del host (`getent group docker`), ver [ENVIRONMENT.md](docs/ENVIRONMENT.md).

### Panel conectado a la Pi por SPI

Los mismos requisitos, más SPI habilitado en la Pi. `docker-compose.spi.yml` necesita los ID de grupo del host para `spi` y `gpio` en `SPI_GID` y `GPIO_GID`, y compose se niega a arrancar sin ellos. Léelos con `getent group spi` y `getent group gpio` (el tercer campo), o ponlos en `.env`:

```bash
export SPI_GID=$(getent group spi | cut -d: -f3) GPIO_GID=$(getent group gpio | cut -d: -f3)
DISPLAY_MODE=raspberry docker compose -f docker-compose.yml -f docker-compose.pi.yml -f docker-compose.spi.yml up -d
```

> [!TIP]
> Los ID de grupo (`DOCKER_GID`, `SPI_GID`, `GPIO_GID`), la clave del clima, el chip GPIO y el resto de los ajustes están en [ENVIRONMENT.md](docs/ENVIRONMENT.md).

## Configuración

Los ajustes se leen de variables de entorno. Un valor vacío equivale al valor por defecto, y un valor mal formado vuelve al valor por defecto con una advertencia en el registro. La referencia completa, con qué archivo de compose pasa cada variable, está en [ENVIRONMENT.md](docs/ENVIRONMENT.md).

| Variable | Valor por defecto | Significado |
|---|---|---|
| `DISPLAY_MODE` | `auto` | `auto`, `window`, `esp32` o `raspberry`. `auto` elige `raspberry` en Linux ARM y `window` en el resto. Compose y la imagen usan `esp32` por defecto |
| `ESP32_HOST` | vacío | Dirección del ESP32. Obligatoria en modo `esp32` |
| `ESP32_PORT` | `8080` | Puerto TCP del firmware |
| `GPIO_CHIP` | `/dev/gpiochip0` | Dispositivo GPIO. `/dev/gpiochip4` en kernels antiguos de la Pi 5 |
| `PANEL_COLUMN_OFFSET`, `PANEL_ROW_OFFSET` | `0` | Píxeles que se suman a cada dirección de ventana en el panel de la Pi. Algunos módulos necesitan 2 y 3 |
| `LCDSTATS_DEMO` | `true` salvo en Linux | Métricas, clima y contenedores simulados |
| `LCDSTATS_PUBLIC_IP` | `true` | `false` omite la consulta de la IP pública |
| `LCDSTATS_GIF_PATH` | `resources/duck.gif` | Animación de la cuarta pantalla |
| `WEATHER_API_KEY` | sin definir | Clave de [WeatherAPI.com](https://www.weatherapi.com/). Sin ella la pantalla de clima muestra una indicación |
| `WEATHER_LOCATION` | coordenadas de ejemplo | Coordenadas o nombre de un lugar |
| `WEATHER_UPDATE_INTERVAL` | `900` | Segundos entre actualizaciones, mínimo 60 |

## La caja

La caja impresa en 3D es un diseño propio: un marco frontal para el panel, dos tapas traseras (una para el ESP32-C3 con un recorte USB-C y otra para cablear directo a una Pi), un inserto interno para el ESP32 y una abrazadera con brazos regulables para colgarla del marco de un monitor. Los archivos STL están en Thingiverse bajo CC BY-SA 4.0: https://www.thingiverse.com/thing:7218125

<p align="center">
  <img src="docs/assets/photos/device-esp32-waiting.jpg" alt="El montaje con ESP32 esperando un cliente, con la mascota tapando las direcciones" width="420">
  <br>
  <sub>El montaje con ESP32 esperando un cliente. El texto en pantalla de esta foto está en español; el firmware de este repositorio muestra inglés. La mascota tapa las direcciones.</sub>
</p>

## Profundizar

| Documento | Contenido |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Módulos, flujo de cuadros, hilos, el protocolo del ESP32, apagado |
| [HARDWARE.md](docs/HARDWARE.md) | Cableado de la Pi y del ESP32, el driver ILI9163, el firmware |
| [ENVIRONMENT.md](docs/ENVIRONMENT.md) | Cada variable y opción, capas de compose, imagen Docker, ejecución local |
| [TESTING.md](docs/TESTING.md) | pytest, cobertura, proveedores demo, capturas, el perfil de SonarQube |
| [CI.md](docs/CI.md) | Trabajos de GitHub Actions, ruff, Dependabot, flujo de ramas |
| [ROADMAP.md](docs/ROADMAP.md) | Lo pendiente y lo que viene |

Los documentos profundos están solo en inglés.

## Contribuir

Crea una rama desde `develop`, mantén cada commit en una unidad de trabajo con sus pruebas y su documentación, y usa commits convencionales. Antes de abrir un pull request hacia `develop`:

```bash
python -m pip install -e ".[dev]"
python -m ruff check . && python -m ruff format --check .
python -m pytest
```

Los cambios en el Dockerfile o en los archivos de compose requieren un `docker build -t lcdstats .` local, y los cambios de firmware requieren cargarlo a mano, porque CI cubre la compilación de Docker pero no el firmware.

## Licencia

El código está bajo la [licencia MIT](LICENSE). Las fuentes, las ilustraciones y las fotos están listadas en [ASSETS-LICENSES.md](ASSETS-LICENSES.md): las fuentes conservan su propia licencia, las ilustraciones originales son MIT y las fotos del dispositivo son CC BY-SA 4.0, igual que la caja. La idea nació de [mklements/OLED_Stats](https://github.com/mklements/OLED_Stats), gracias por la chispa.

---

<p align="center">
  <img src="docs/assets/brand/duck-x4.gif" alt="El pato con casco bailando" width="96"><br>
  Hecho con cariño por Kevin Feuerschvenger · Ingeniero de Software (bajo estricta supervisión del pato)<br>
  <a href="https://github.com/kfeuerschvenger">GitHub</a> · <a href="https://www.linkedin.com/in/kevin-feuerschvenger/">LinkedIn</a> · <a href="https://feuerschvenger.com/">Sitio web</a>
</p>
