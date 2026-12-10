<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/banner-dark.svg">
    <img src="docs/assets/brand/banner-light.svg" alt="lcdstats: a hard-hat duck in sunglasses supervising a tiny LCD" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/kfeuerschvenger/lcdstats/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/kfeuerschvenger/lcdstats/ci.yml?branch=main&style=flat-square&label=CI" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FFD23F?style=flat-square" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/raspberry%20pi-5-C51A4A?style=flat-square&logo=raspberrypi&logoColor=white" alt="Raspberry Pi 5">
  <img src="https://img.shields.io/badge/esp32--c3-wifi-E7352C?style=flat-square&logo=espressif&logoColor=white" alt="ESP32-C3">
</p>

<p align="center"><b>English</b> · <a href="README_es.md">Español</a></p>

<p align="center">
  <a href="docs/assets/screens/hero.mp4">
    <img src="docs/assets/screens/hero.gif" alt="The four screens cycling on the LCD: system, weather, Docker, then the duck dancing, with the long-press ring filling at the end" width="100%">
  </a>
</p>

**Your Pi's vitals on a 128x128 screen, supervised by a duck.**

lcdstats turns a tiny 1.44 inch LCD into a site office for your Raspberry Pi: CPU, temperature, memory, disk, addresses, weather and running containers, one button to flip between them. That is 16,384 pixels, and every one of them is on the payroll.

The foreman is a duck in a hard hat and dark glasses, and he takes the daily report seriously. He inspects the Pi every second, files the numbers on screen, and does a little dance on the fourth screen when the inspection is over. Quack, sparingly.

## The daily report

Four screens, one button. A short press moves to the next one, a long press (3 seconds) puts the display to sleep, and the ring on screen fills up to tell you the foreman heard you. The images below are rendered by the real code with simulated data.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/screens/system-framed.png" alt="System screen: temperature, memory, disk, CPU, addresses and uptime" width="300"><br>
      <b>System</b><br>
      Temperature, memory, disk, CPU, both IP addresses and uptime, coloured by how worried the foreman is.
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/screens/weather-framed.png" alt="Weather screen: current conditions with a refresh countdown" width="300"><br>
      <b>Weather</b><br>
      Current conditions from WeatherAPI.com, with a countdown to the next refresh. Bring your own free key.
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/screens/docker-framed.png" alt="Docker screen: running containers with their uptime" width="300"><br>
      <b>Docker</b><br>
      Running containers and how long each has been on shift, paged when there are more than five.
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/screens/duck-framed.png" alt="Fourth screen: the hard-hat duck mid-dance" width="300"><br>
      <b>The duck</b><br>
      An animation slot for the foreman. Swap in any GIF with one setting.
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/photos/device-stats.jpg" alt="The finished build in its 3D-printed enclosure showing the system screen" width="420">
  <br>
  <sub>The real thing, in the 3D-printed enclosure (<a href="#the-enclosure">details below</a>).</sub>
</p>

## What makes it special

- **Two ways to light the panel.** Wire the ILI9163 straight to the Pi over SPI, or let the Pi stream frames over Wi-Fi to an ESP32-C3 that drives the same panel. A third mode, a desktop window, is there for development.
- **A hand-written ILI9163 driver.** I could not find a maintained CPython driver for this panel that runs on a Pi through `spidev`, so [`devices/ILI9163.py`](devices/ILI9163.py) is written for this project. It sends a full frame in one SPI transfer and recovers from bus errors with backoff. See [HARDWARE.md](docs/HARDWARE.md#the-ili9163-driver).
- **The screen never waits for the network.** Providers poll on background threads and publish immutable snapshots, so drawing never blocks. Frames are cached and the drivers skip identical ones.
- **Demo mode out of the box.** On Windows and macOS every provider is simulated, so you can see all four screens without any hardware.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "secondaryColor": "#0E1116", "tertiaryColor": "#FFFFFF", "fontFamily": "monospace"}}}%%
flowchart LR
    APP["lcdstats<br/>Python, 30 FPS"]:::app
    APP -->|"SPI, 30 MHz"| LCD1["ILI9163 panel<br/>wired to the Pi"]:::lcd
    APP -->|"TCP 8080, RGB565"| ESP["ESP32-C3<br/>over Wi-Fi"]:::esp
    ESP -->|"SPI, 30 MHz"| LCD2["ILI9163 panel"]:::lcd
    APP -->|"in-process"| WIN["Tk window<br/>for development"]:::win

    classDef app fill:#FF8C1A,stroke:#0E1116,color:#0E1116
    classDef lcd fill:#0E1116,stroke:#39FF6A,color:#39FF6A
    classDef esp fill:#FFD23F,stroke:#0E1116,color:#0E1116
    classDef win fill:#2196F3,stroke:#0E1116,color:#FFFFFF
```

## Under the hood

Providers (metrics, weather, containers) run on their own threads and publish frozen snapshots. The four screens only read those snapshots, `compose_frame` renders them to an RGB image, and a device driver packs it to RGB565 and ships it out. The same composition path is used by the main loop, the tests and the screenshot tool, so what is tested is what is displayed. The full tour is in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

<p>
  <img src="https://skillicons.dev/icons?i=python" alt="Python" title="Python" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=raspberrypi" alt="Raspberry Pi" title="Raspberry Pi" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=arduino" alt="Arduino" title="Arduino" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=docker" alt="Docker" title="Docker" width="48">&nbsp;
  <img src="https://skillicons.dev/icons?i=githubactions" alt="GitHub Actions" title="GitHub Actions" width="48">
</p>

## Quick start

Pick one path: a desktop window with no hardware, an ESP32-C3 over Wi-Fi, or a panel wired straight to the Pi over SPI. The window demo shows simulated data. The two Docker paths show the Pi's real metrics and containers because they include `docker-compose.pi.yml`.

### No hardware: desktop window

Simulated data, nothing to wire. Linux and macOS (bash). Prerequisite: `sudo apt install python3-venv python3-tk` on Debian and Ubuntu, `brew install python-tk` for Homebrew Python on macOS, and the Tk and venv packages of your distribution elsewhere.

```bash
git clone https://github.com/kfeuerschvenger/lcdstats.git
cd lcdstats
python3 -m venv .venv
.venv/bin/pip install -r requirements-windows.txt
LCDSTATS_DEMO=true .venv/bin/python stats.py --display window
```

Windows (PowerShell). Demo data is the default on Windows, so no variable is needed:

```powershell
git clone https://github.com/kfeuerschvenger/lcdstats.git
cd lcdstats
python -m venv .venv
.venv\Scripts\pip install -r requirements-windows.txt
.venv\Scripts\python stats.py --display window
```

`requirements-windows.txt` is the desktop dependency set for any OS: it has no hardware drivers. The space bar is the button. On macOS demo data is also the default, so `LCDSTATS_DEMO=true` is optional there.

### ESP32-C3 over Wi-Fi

You need a Pi with Docker and Docker Compose v2, and an ESP32-C3 flashed with the firmware in [`esp32_display_server/`](esp32_display_server/) (see [HARDWARE.md](docs/HARDWARE.md#esp32-c3-firmware)). Clone the repository, then put `ESP32_HOST=<esp32-address>` in a `.env` file next to `docker-compose.yml`:

```bash
git clone https://github.com/kfeuerschvenger/lcdstats.git && cd lcdstats
# create .env here with ESP32_HOST=<esp32-address>
docker compose -f docker-compose.yml -f docker-compose.pi.yml up -d
docker compose logs -f
```

This shows the Pi's real metrics and containers. Drop `-f docker-compose.pi.yml` to get simulated data instead. If the Docker screen shows an error, set `DOCKER_GID` to the host docker group (`getent group docker`), see [ENVIRONMENT.md](docs/ENVIRONMENT.md).

### Panel wired to the Pi over SPI

Same prerequisites, plus SPI enabled on the Pi. `docker-compose.spi.yml` needs the host group IDs of `spi` and `gpio` in `SPI_GID` and `GPIO_GID`, and compose refuses to start without them. Read them with `getent group spi` and `getent group gpio` (the third field), or put both in `.env`:

```bash
export SPI_GID=$(getent group spi | cut -d: -f3) GPIO_GID=$(getent group gpio | cut -d: -f3)
DISPLAY_MODE=raspberry docker compose -f docker-compose.yml -f docker-compose.pi.yml -f docker-compose.spi.yml up -d
```

> [!TIP]
> Group IDs (`DOCKER_GID`, `SPI_GID`, `GPIO_GID`), the weather key, GPIO chip and every other setting are covered in [ENVIRONMENT.md](docs/ENVIRONMENT.md).

## Configuration

Settings come from environment variables. An empty value means the default, and a malformed value falls back to the default with a warning in the log. The full reference, including which compose file passes what, is in [ENVIRONMENT.md](docs/ENVIRONMENT.md).

| Variable | Default | Meaning |
|---|---|---|
| `DISPLAY_MODE` | `auto` | `auto`, `window`, `esp32` or `raspberry`. `auto` picks `raspberry` on ARM Linux, `window` elsewhere. Compose and the image default to `esp32` |
| `ESP32_HOST` | empty | Address of the ESP32. Required in `esp32` mode |
| `ESP32_PORT` | `8080` | TCP port of the firmware |
| `GPIO_CHIP` | `/dev/gpiochip0` | GPIO device. `/dev/gpiochip4` on older Pi 5 kernels |
| `PANEL_COLUMN_OFFSET`, `PANEL_ROW_OFFSET` | `0` | Pixels added to every window address on the Pi panel. Some modules need 2 and 3 |
| `LCDSTATS_DEMO` | `true` except on Linux | Simulated metrics, weather and containers |
| `LCDSTATS_PUBLIC_IP` | `true` | `false` skips the public IP lookup |
| `LCDSTATS_GIF_PATH` | `resources/duck.gif` | Animation for the fourth screen |
| `WEATHER_API_KEY` | not set | [WeatherAPI.com](https://www.weatherapi.com/) key. Without it the weather screen shows a hint |
| `WEATHER_LOCATION` | placeholder coordinates | Coordinates or a place name |
| `WEATHER_UPDATE_INTERVAL` | `900` | Seconds between refreshes, minimum 60 |

## The enclosure

The 3D-printed enclosure is my own design: a front frame for the panel, two back covers (one for the ESP32-C3 with a USB-C cutout, one for wiring straight to a Pi), an internal ESP32 insert, and a clamp with adjustable arms to hang it on a monitor frame. The STL files are on Thingiverse under CC BY-SA 4.0: https://www.thingiverse.com/thing:7218125

<p align="center">
  <img src="docs/assets/photos/device-esp32-waiting.jpg" alt="The ESP32 build waiting for a client, with the mascot covering the addresses" width="420">
  <br>
  <sub>The ESP32 build waiting for a client. The on-screen text in this photo is Spanish; the firmware in this repository shows English. The mascot covers the addresses.</sub>
</p>

## Dive deeper

| Doc | What is inside |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Modules, frame flow, threading, the ESP32 protocol, shutdown |
| [HARDWARE.md](docs/HARDWARE.md) | Wiring for the Pi and the ESP32, the ILI9163 driver, the firmware |
| [ENVIRONMENT.md](docs/ENVIRONMENT.md) | Every variable and flag, compose layers, Docker image, local runs |
| [TESTING.md](docs/TESTING.md) | pytest, coverage, demo providers, screenshots, the SonarQube profile |
| [CI.md](docs/CI.md) | GitHub Actions jobs, ruff, Dependabot, branch flow |
| [ROADMAP.md](docs/ROADMAP.md) | What is pending and what is next |

The deep docs are English only.

## Contributing

Branch from `develop`, keep each commit to one work unit with its tests and docs, and use conventional commits. Before opening a pull request into `develop`:

```bash
python -m pip install -e ".[dev]"
python -m ruff check . && python -m ruff format --check .
python -m pytest
```

Changes to the Dockerfile or the compose files need a local `docker build -t lcdstats .`, and firmware changes need a manual flash, because CI covers the Docker build but not the firmware.

## Licence

The code is under the [MIT licence](LICENSE). Fonts, artwork and photos are listed in [ASSETS-LICENSES.md](ASSETS-LICENSES.md): the fonts keep their own licences, the original artwork is MIT, and the device photos are CC BY-SA 4.0 like the enclosure. The idea started from [mklements/OLED_Stats](https://github.com/mklements/OLED_Stats), thanks for the spark.

---

<p align="center">
  <img src="docs/assets/brand/duck-x4.gif" alt="The hard-hat duck dancing" width="96"><br>
  Built with care by Kevin Feuerschvenger · Software Engineer (under strict duck supervision)<br>
  <a href="https://github.com/kfeuerschvenger">GitHub</a> · <a href="https://www.linkedin.com/in/kevin-feuerschvenger/">LinkedIn</a> · <a href="https://feuerschvenger.com/">Website</a>
</p>
