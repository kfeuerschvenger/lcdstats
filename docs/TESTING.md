<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# Testing

pytest layout, fixtures and fakes, coverage, the demo providers, the screenshot pipeline and the strict SonarQube profile. No test needs hardware, the network, Docker or a display server. The Tk window tests need `tkinter` to be importable (`python3-tk` on Debian and Ubuntu) but no display.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
flowchart LR
  T[pytest tests/] --> F[conftest fixtures]
  F --> DP[demo providers plus a fixed clock]
  T --> FS[fake spidev and periphery]
  T --> FW[fake firmware on a socket pair]
  T -.->|never| HW[hardware, network, Docker]
  T --> COV[coverage.xml]
  COV --> SQ[SonarQube scan]
  M[tools/hardware_demo.py] -->|manual, Pi only| HW
  SH[tools/showcase] -->|renders with demo data| IMG[docs/assets/screens]
```

## Running

Linux and macOS (bash). On Debian and Ubuntu install `python3-venv` and `python3-tk` first, see [ENVIRONMENT.md](ENVIRONMENT.md):

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

- Configuration lives in `pyproject.toml`: `testpaths = ["tests"]`, `pythonpath = ["."]`, `addopts = "-ra"`.
- `filterwarnings = ["error"]`: any warning, including a Pillow or numpy deprecation, fails the test. Fix the cause instead of silencing it.
- One file: `python -m pytest tests/test_screens.py`. One test by name: `python -m pytest -k weather`.
- CI runs the same command on three combinations, see [CI.md](CI.md). The Pillow 12.0.0 job guards the claimed minimum version.

## Coverage

The `dev` extra includes `pytest-cov`, configured in `pyproject.toml` to measure the whole tree except `tests/`, `tools/` and `.venv/`, with relative paths so the report is portable.

```bash
python -m pytest --cov --cov-report=term-missing
python -m pytest --cov --cov-report=xml        # writes coverage.xml
```

Run `python -m pytest --cov --cov-report=term-missing` for the current test count and the per-module coverage. The CI job on Python 3.13 uploads `coverage.xml` as an artifact.

## Layout

| File | Covers |
|---|---|
| `conftest.py` | Shared fixtures |
| `test_config.py` | `load_config`: defaults, empty and malformed values, ranges, the display mode, demo flag and legacy variable, GPIO chip, GIF path, the key not in `repr`, frozen config, warnings |
| `test_app.py` | `stats.py`: exit codes, cleanup, `KeyboardInterrupt`, SIGTERM, ESP32 without a host, shutdown order, a stuck poller not holding shutdown, frame reuse, resend interval, heartbeat |
| `test_frame_cache.py` | `FrameCache` and the cache keys of the screens and the manager |
| `test_screens.py` | The four screens rendered with demo or static providers: non-empty 128x128 output, determinism for a fixed clock |
| `test_input_and_manager.py` | The button state machine and `ScreenManager` |
| `test_metrics_provider.py` | `/proc` and `/sys` parsers on fixture text, CPU delta, public address limits |
| `test_weather_provider.py` | Parsing, last good data kept on failure, the key never in an error message |
| `test_container_provider.py` | Status mapping, start-time cache, connection failure and recovery, SDK missing |
| `test_demo_providers_and_poller.py` | Determinism of the demo providers, `Poller` delays, retry, stop |
| `test_esp32_display.py` | `ESP32WiFiDisplay` against a fake firmware |
| `test_ili9163.py` | The driver with fake `spidev` and `periphery` |
| `test_fake_display.py` | The Tk window driver |
| `test_formatting.py`, `test_helpers.py` | Text formatting, colour ramps, RGB565 packing, weather tables, `compose_frame` |
| `test_logger.py` | Logger setup, no duplicate handlers, no ANSI off a TTY, log file |
| `test_showcase.py` | The screenshot rig and its guards |

## Fixtures

| Fixture | Value |
|---|---|
| `config` | `load_config({"LCDSTATS_DEMO": "true"})` |
| `clock` | A fixed clock the test moves by hand |
| `context` | A `ScreenContext` with the fixed clock and a fixed wall-clock time |
| `providers` | The three demo providers driven by the fixed clock |

Every value in the demo providers is a pure function of the clock, so a screen rendered at a given reading is reproducible. Collaborators are injected instead of patched: clocks, the HTTP getter, the Docker client factory, the socket connector, the `/proc` and `/sys` roots, the button reader and `main(argv, env)`.

### ILI9163 tests

The `driver` fixture puts fake `periphery` and `spidev` modules in `sys.modules`, patches `time.sleep` to a no-op and re-imports the driver. The fake `xfer2` raises, so any use of it for a frame fails. The tests assert one `writebytes2` call of 32768 bytes in big-endian, no resend of an identical frame, backoff and log throttling, recovery, idempotent `close`, chip select released after a failed write, no leaked GPIO lines after a failed init and a rejected rotation. Because the module imports `spidev` at the top, never import `devices.ILI9163` at the top of a test module.

### ESP32 harness

Each connection is a `socket.socketpair()`: the client gets one end and a `FakeFirmware` thread runs on the other, so no real socket is used. The fake firmware sends the handshake, answers each `DISPLAY` header, records the payload and can be told to stay silent, drop the connection or advertise a different format. An autouse fixture shrinks the reconnect and retry timings so reconnect tests finish in milliseconds, and `wait_until(predicate, timeout)` replaces fixed sleeps.

On Linux, `close()` does not release a socket that another thread is blocked on in `recv()`, so the peer would never see the hang up. The fake firmware and the production client both call `shutdown(SHUT_RDWR)` before `close()`. A test that only closes one side passes on Windows and can hang on a Linux runner.

## Demo providers

`providers/demo.py` is production code that doubles as test data. The demo metrics, weather and container providers take an injected clock and never touch the host, the network or Docker. The app uses them for `LCDSTATS_DEMO`, the tests use them for fixed states, and the screenshot tool renders with them.

## Screenshots

[`tools/showcase`](../tools/showcase/README.md) retakes the stills and the hero animation in `docs/assets/screens/`, rendering the real screens headless. Before rendering it asserts that the demo flag is on, that the providers are the demo classes and that the addresses shown are inside the RFC 5737 ranges, and it exits non-zero otherwise.

```bash
python -m tools.showcase.capture                     # every shot
SLUGS=system,duck python -m tools.showcase.capture   # some shots
FFMPEG=/path/to/ffmpeg python -m tools.showcase.capture --out some/dir
```

In PowerShell set the variables on their own lines first. They last for the whole session, so remove `SLUGS` afterwards or later runs capture only those shots:

```powershell
$env:FFMPEG = "C:\path\to\ffmpeg.exe"
$env:SLUGS = "system,duck"
python -m tools.showcase.capture
Remove-Item Env:SLUGS
```

The stills need only Pillow. The hero needs ffmpeg, set through `FFMPEG` or on the `PATH`, and must stay under 8 MB. The pipeline is covered by `test_showcase.py`.

## SonarQube

The repository carries `sonar-project.properties` with the source and test layout, Python versions 3.11 to 3.13 and the coverage report path. It holds no credentials. The target is zero open issues under a strict profile: the standard Sonar way profile plus every non-deprecated Python rule. The profile and its rule settings live on the maintainer's SonarQube server, not in this repository. Two rules are handled on purpose there: S1722 is deactivated because it targets Python 2 and contradicts ruff's UP004, and S930 on `ImageFont.load_default(size)` is marked a false positive because of a stale Pillow stub.

Run a local scan against your own SonarQube server. `sonar-scanner` reads the token from the `SONAR_TOKEN` environment variable, so no token option is passed on the command line. Take the value from a secret store and never write a literal token in a script or a committed file.

```bash
python -m pytest --cov --cov-report=xml
export SONAR_TOKEN="<value from your secret store>"
sonar-scanner -Dsonar.host.url=http://localhost:9000
```

```powershell
python -m pytest --cov --cov-report=xml
$env:SONAR_TOKEN = "<value from your secret store>"
sonar-scanner -Dsonar.host.url=http://localhost:9000
```

Create the strict profile in your server and assign it to the project before scanning.

## Not covered by pytest

- The real SPI panel, the GPIO button, the ESP32 firmware and the physical protocol exchange.
- A real Docker daemon and real WeatherAPI responses.
- The compose files (CI builds the image but does not start it) and the firmware C++ code (no compile step in CI).

## Manual hardware demos

Run on the Raspberry Pi from the repository root. They open the real `ILI9163` with the same pins and `GPIO_CHIP` as the app, so stop the app first.

```bash
python -m tools.hardware_demo            # interactive menu
python -m tools.hardware_demo all        # every demo
python -m tools.hardware_demo colors     # one demo: grid, image or colors
```

| Demo | What it shows |
|---|---|
| `grid` | White line on the left edge, grey square top left, red line across the middle, 5 s. Checks orientation and offsets |
| `image` | `tests/resources/test.bmp` resized to 128x128, 5 s |
| `colors` | Red, green, blue, yellow, cyan, magenta, white and black fills, 1 s each |

An unknown demo name prints the available names and returns exit code 2. The display is cleared and closed in a `finally`.

---

[Back to the README](../README.md) · Previous: [ENVIRONMENT.md](ENVIRONMENT.md) · Next: [CI.md](CI.md)
