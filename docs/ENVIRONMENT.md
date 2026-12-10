<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# Environment

Every environment variable, the command line flags, the compose layers, the Docker image and the ways to run lcdstats locally.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
flowchart TD
  ENV[Process environment] --> LC[load_config]
  DOT[.env next to docker-compose.yml] --> COMP[Compose substitution]
  COMP --> ENV
  LC --> CFG[Frozen Config]
  CLI[stats.py flags] --> PA[parse_args]
  CFG --> PA
  PA --> RUN[main]
  CFG --> RUN
```

## How configuration is read

- `load_config(env)` reads a mapping and returns a frozen `Config`. The application passes `os.environ`, tests pass a plain dict.
- An empty or whitespace-only value counts as unset and gives the default. Compose passes `${VAR:-}` as an empty string, so this is deliberate.
- A malformed value never raises. It falls back to the default and the message is logged as a warning at startup.
- Numbers must be finite and in range. Booleans accept `1 true yes on` and `0 false no off`, case-insensitive.
- Only the variables below are read. FPS, pins, intervals, scale factor and temperature thresholds are code defaults that need a code edit.

## Environment variables

| Variable | Default | Used by | Meaning |
|---|---|---|---|
| `DISPLAY_MODE` | `auto` | App, base compose (default `esp32`), image (`esp32`) | `auto`, `window`, `esp32` or `raspberry`, lowercased. An unknown value falls back to `auto` with a warning. The `--display` flag defaults to it |
| `ESP32_HOST` | empty | App, base compose | Address of the ESP32. Needed only for `esp32` mode. Empty in that mode stops startup with exit code 1 |
| `ESP32_PORT` | `8080` | App only | Integer 1 to 65535. Not passed through by compose |
| `PANEL_COLUMN_OFFSET`, `PANEL_ROW_OFFSET` | `0` | App, SPI compose | Pixels added to every column and row window address of the Pi panel, 0 to 64. Some 128x128 modules need 2 and 3. See [HARDWARE.md](HARDWARE.md#the-ili9163-driver) |
| `GPIO_CHIP` | `/dev/gpiochip0` | App, SPI compose | GPIO device for the DC, RST, CS and button lines. `/dev/gpiochip4` on older Pi 5 kernels |
| `LCDSTATS_DEMO` | `true` off Linux, `false` on Linux | App, base compose (`true`), Pi compose (`false`) | `true` makes every provider return simulated data |
| `IS_RASPBERRY` | unset | App only | Legacy. Read only when `LCDSTATS_DEMO` is unset or empty. `true` means real data |
| `LCDSTATS_PUBLIC_IP` | `true` | App, base compose | `false` skips the public address lookup and shows `disabled` |
| `LCDSTATS_GIF_PATH` | `resources/duck.gif` in the source tree | App only | Animation for the fourth screen. A missing or unreadable file shows a placeholder. Not passed through by compose |
| `WEATHER_API_KEY` | placeholder, meaning not configured | App, base compose | [WeatherAPI.com](https://www.weatherapi.com/) key. Excluded from `repr` and redacted in logs |
| `WEATHER_LOCATION` | placeholder coordinates | App, base compose | Coordinates or a place name for the weather query |
| `WEATHER_UPDATE_INTERVAL` | `900` seconds | App only | Minimum 60. A smaller value falls back to 900 with a warning. Not passed through by compose |
| `LCDSTATS_HEARTBEAT_FILE` | unset | App, image (`/tmp/lcdstats.heartbeat`) | File the main loop touches about once a second. Unset means no heartbeat |
| `NO_COLOR` | unset | Logger | Any non-empty value turns off ANSI colour in the console log |
| `DOCKER_GID` | `999` | Pi compose | Compose only. Group ID added to the container so it can read the Docker socket. Find it with `getent group docker` |
| `SPI_GID`, `GPIO_GID` | none, required | SPI compose | Compose only. Host group IDs of `spi` and `gpio`, from `getent group spi gpio`. Compose stops with a message when either is unset |

The Docker SDK also reads its own variables (for example `DOCKER_HOST`) through `docker.from_env`. lcdstats does not read them.

Demo versus real is decided once in `load_config`. With demo on, the weather screen raises no key warning and the container screen shows `Demo data`. Real metrics need `/proc` and `/sys`: on Windows or macOS with `LCDSTATS_DEMO=false` the metric fields are empty and the screen shows `N/A`.

## Command line flags

```bash
python stats.py [--display {auto,window,esp32,raspberry}] [--esp32-host HOST] [--debug] [--log-file PATH]
```

| Flag | Default | Notes |
|---|---|---|
| `--display` | `DISPLAY_MODE` or `auto` | `auto` is `raspberry` on ARM Linux, else `window`. An x86 Linux server with `auto` picks `window`, which needs Tk and a display |
| `--esp32-host` | `ESP32_HOST` | An empty string counts as not set |
| `--debug` | off | Console level DEBUG instead of INFO |
| `--log-file` | none | Also write to a rotating file, 1,000,000 bytes and 3 backups. Parent directories are created |

Exit code 1 when `esp32` mode has no host or on a fatal error.

## Local runs

Desktop window with simulated data (Windows and macOS by default, any OS with `LCDSTATS_DEMO=true`). Linux and macOS (bash):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-windows.txt
LCDSTATS_DEMO=true .venv/bin/python stats.py --display window
```

Windows (PowerShell), where demo data is the default:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-windows.txt
.venv\Scripts\python stats.py --display window
```

`tkinter` ships with the Windows Python. On Debian and Ubuntu install `sudo apt install python3-venv python3-tk` and run on a desktop session. On macOS with Homebrew Python install `brew install python-tk`. The window is titled `Fake LCD Display`, the space bar is the button and closing the window stops the app. `requirements-windows.txt` is the desktop dependency set for any OS: it has no hardware drivers.

Windows against a real ESP32: `python stats.py --display esp32 --esp32-host <esp32-address>`.

Raspberry Pi or Linux, native:

```bash
sudo apt update && sudo apt install -y python3-venv python3-dev build-essential
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python stats.py --display raspberry
```

The packages are the ones pip needs: `python3-venv` for the virtual environment, and `python3-dev` plus `build-essential` because `spidev` has no prebuilt aarch64 wheel and is compiled during install. Pillow and numpy install from wheels, and `python-periphery` is pure Python, so no image or GPIO libraries are required. `requirements.txt` adds `python-periphery` and `spidev` on Linux. Real metrics are the default there. SPI must be enabled and `/dev/spidev0.0` must exist, see [HARDWARE.md](HARDWARE.md).

Editable install for development: `python -m pip install -e ".[dev]"`. The extras are `pi` (drivers) and `dev` (pytest, pytest-cov, ruff).

Demo values drift smoothly because the demo providers read the monotonic clock: the metrics move within plausible ranges, the container list changes state over time, and the weather reading is for a placeholder city. The addresses shown come from the documentation ranges. The exact values live in [`providers/demo.py`](../providers/demo.py).

Weather: set `WEATHER_API_KEY`, and optionally `WEATHER_LOCATION`, in the environment. Animation: set `LCDSTATS_GIF_PATH`, or replace `resources/duck.gif`.

## Docker image

- Needs BuildKit (the default builder in Docker 23 and newer), because the runtime stage uses `RUN --mount=type=bind,from=builder`. Compose v2 is expected.
- Stage 1 (`python:3.11-slim-bookworm` with `gcc`) builds wheels into `/wheels`, because `spidev` has no prebuilt aarch64 wheel.
- Stage 2 installs from those wheels with `--no-index`, copies only the modules the application imports plus `fonts/` and `resources/`, and runs as the unprivileged user `lcdstats` (uid 10001). There is no compiler in the final image.
- Baked in: `PYTHONUNBUFFERED=1`, `DISPLAY_MODE=esp32`, `LCDSTATS_HEARTBEAT_FILE=/tmp/lcdstats.heartbeat`.
- `HEALTHCHECK` every 30 s with a 5 s timeout, a 30 s start period and 3 retries. It passes when the heartbeat file is under 30 s old, so a hung main loop is reported unhealthy.
- `CMD` runs `exec python stats.py --display "$DISPLAY_MODE" --esp32-host "$ESP32_HOST"`, so Python is PID 1 and SIGTERM reaches the app.
- `.dockerignore` keeps tests, docs, markdown, firmware, compose files and `.env*` out of the build context.
- The slim image has no Tk, so `window` mode does not work in the container.

By hand:

```bash
docker build -t lcdstats .
docker run -d --name lcdstats --network host -e DISPLAY_MODE=esp32 -e ESP32_HOST=<esp32-address> lcdstats
```

## Compose files

| File | Adds |
|---|---|
| `docker-compose.yml` | Service `lcdstats`, `build: .`, `restart: unless-stopped`, host networking, `json-file` logging (10m, 3 files). Passes `DISPLAY_MODE` (default `esp32`), `LCDSTATS_DEMO: "true"`, `LCDSTATS_PUBLIC_IP`, `ESP32_HOST`, `WEATHER_API_KEY` and `WEATHER_LOCATION` |
| `docker-compose.pi.yml` | `LCDSTATS_DEMO: "false"`, mounts `/var/run/docker.sock`, adds the host docker group through `DOCKER_GID` |
| `docker-compose.spi.yml` | `GPIO_CHIP` (default `/dev/gpiochip0`), devices `${GPIO_CHIP}` and `/dev/spidev0.0`, and the `spi` and `gpio` groups through `SPI_GID` and `GPIO_GID` |

| Goal | Command |
|---|---|
| ESP32 display, simulated data | `docker compose up -d` |
| ESP32 display, real host metrics and containers | `docker compose -f docker-compose.yml -f docker-compose.pi.yml up -d` |
| SPI display wired to the Pi, real data | `DISPLAY_MODE=raspberry docker compose -f docker-compose.yml -f docker-compose.pi.yml -f docker-compose.spi.yml up -d`, with `SPI_GID` and `GPIO_GID` set first (`getent group spi`, `getent group gpio`, third field, or in `.env`). Compose refuses to start without them |

Host networking lets the container reach the ESP32 on the LAN and read the host's `/proc` and `/sys` without privileges. Mounting the Docker socket is equivalent to root on the host: put a read-only socket proxy in front of it if that matters to you.

The SPI file is separate because Docker refuses to start a container that lists a missing device, and `/dev/spidev0.0` exists only with SPI enabled. Base plus SPI without the Pi file runs the SPI display with simulated data.

Compose reads a `.env` file next to `docker-compose.yml` for `${VAR}` substitution. `.env` and `.env.*` are gitignored except `.env.example`. Put `ESP32_HOST`, `WEATHER_API_KEY` and the group IDs there. `ESP32_PORT`, `WEATHER_UPDATE_INTERVAL` and `LCDSTATS_GIF_PATH` are not wired through compose.

Useful commands: `docker compose logs -f`, `docker logs lcdstats`, `docker compose down`, `docker compose build --no-cache`.

## Troubleshooting

| Symptom | Check |
|---|---|
| Exit code 1 at startup in `esp32` mode | `ESP32_HOST` is empty |
| Panel stays blank on the Pi path | SPI is enabled, `/dev/spidev0.0` exists, `GPIO_CHIP` matches `ls -l /dev/gpiochip*` |
| Compose refuses to start with the SPI file | `SPI_GID` and `GPIO_GID` are set from `getent group spi gpio` |
| Docker screen shows an error or `No Docker` | The socket is mounted (Pi compose file) and `DOCKER_GID` matches `getent group docker` |
| Weather screen asks for a key | `WEATHER_API_KEY` is set and not the placeholder |
| Container reported unhealthy | The heartbeat file is not being touched: read `docker compose logs` for a stuck main loop |
| Window mode fails on a Linux server | Tk and a display are required. Use `--display esp32` or run it in demo mode on a desktop |
| ESP32 panel shows the waiting screen | The firmware is idle or the address is wrong: press the button to wake it, check `ESP32_HOST` and port 8080 |

---

[Back to the README](../README.md) · Previous: [HARDWARE.md](HARDWARE.md) · Next: [TESTING.md](TESTING.md)
