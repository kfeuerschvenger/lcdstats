<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# Architecture

How a number on the Pi becomes a pixel on the panel: modules, the frame flow, the four screens, the three display modes, the ESP32 protocol, threads and shutdown. The foreman signs off on this one after a full site inspection.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
flowchart LR
  subgraph Threads[Background threads]
    M[Metrics poller] --> MetricsSnap[(MetricsSnapshot)]
    W[Weather poller] --> WeatherSnap[(WeatherState)]
    D[Docker poller] --> ContainerSnap[(ContainerState)]
  end
  MetricsSnap --> SC[Screen.draw reads a snapshot]
  WeatherSnap --> SC
  ContainerSnap --> SC
  SC --> SM[ScreenManager.draw]
  SM --> CF[compose_frame: RGBA to RGB]
  CF --> FC[FrameCache]
  FC --> DEV{Device.display}
  DEV --> R[ILI9163 over SPI]
  DEV --> E[ESP32 over TCP]
  DEV --> F[Tk window]
```

## Modules

| Module | Role |
|---|---|
| `stats.py` | Entry point. Builds the configuration, providers, screens and device, then runs the main loop. Owns signal handling, the heartbeat file and shutdown |
| `bootstrap.py` | `Providers` container (`metrics`, `weather`, `containers`, with `start()` and `stop()`), `build_providers` (real or demo), `demo_providers`, `build_screens` |
| `config/config.py` | Frozen dataclasses grouped in `Config`. `load_config(env)` takes a mapping and never raises on bad input. See [ENVIRONMENT.md](ENVIRONMENT.md) |
| `providers/models.py` | Frozen snapshots (`MetricsSnapshot`, `WeatherData`, `WeatherState`, `ContainerInfo`, `ContainerState`) and the three provider protocols |
| `providers/poller.py` | `Poller`: a daemon thread repeating a step that returns the delay to the next run. Delays are clamped, an exception is logged and retried |
| `providers/metrics.py` | Reads `/proc` and `/sys` and the root disk, finds the local address with a UDP connect (no packet is sent), and looks up the public address on its own slower poller |
| `providers/weather.py` | WeatherAPI.com client. Keeps the last good data on failure and never puts the key in a message |
| `providers/containers.py` | Docker SDK client. Reconnects after a failure and caches container start times |
| `providers/demo.py` | Deterministic providers driven by an injected clock |
| `views/` | `Screen` base class, `ScreenContext`, and the four screens |
| `screen_manager.py`, `input_handler.py` | Screen switching with the progress ring, and one button state machine for GPIO and keyboard |
| `rendering.py` | `compose_frame` and `FrameCache` |
| `devices/` | `Device` base class and three drivers: `ILI9163`, `ESP32WiFiDisplay`, `FakeDisplay` |
| `resource_manager.py` | Font cache (falls back to Pillow's default font) and the icon name to Line Awesome code point map |
| `utils/rgb565.py` | `pack_rgb565` and `rgb565_to_bytes` with an explicit byte order |

## Frame flow

1. The main loop targets 30 FPS on absolute deadlines: each frame is due one period after the previous deadline, so a late wake-up never lowers the rate, and a loop more than one period behind restarts its schedule from now instead of bursting. The wait is on a `threading.Event`, which the ESP32 next-screen callback and the shutdown flag set, so both are served immediately instead of at the next frame boundary. The loop then updates the screen manager with the elapsed time.
2. The screen manager runs the button state machine, applies any next-screen request raised by another thread, and updates the current screen only when the display is on.
3. `FrameCache.compose` asks the manager for a cache key. A key equal to the previous one, with the same size, returns the stored frame. `None` means "cannot say" and the frame is composed every time.
4. `compose_frame` draws on a transparent RGBA canvas, alpha-composites it over opaque black and converts to RGB, so drivers always receive an opaque image.
5. The frame goes to `device.display` when it changed, or when one second has passed since the last send. The resend covers an ESP32 that reconnected and has nothing on screen yet.
6. In window mode the loop also calls `device.update()` every frame, which is the only place the Tk event loop is pumped.
7. If `LCDSTATS_HEARTBEAT_FILE` is set, the loop touches that file about once a second. A write failure is logged once and never raised.

The same `compose_frame` serves the loop, the tests and the screenshot tool, so what is tested is what is displayed.

### Invariants

- `draw()` never blocks and never calls a provider that can block. Providers return the latest immutable snapshot under a lock.
- A screen's `cache_key()` contains every input of `draw()`. Equal keys mean identical frames.
- The manager's key is `("off", None)` while the display is off, `None` while a button press is in progress (the ring may be drawn; the manager keeps the screen's pixels for the press and draws only the ring on top), otherwise the screen index plus the screen's own key.
- Drivers also skip identical frames: the ILI9163 compares the packed array with its front buffer, the Tk window compares bytes, and the ESP32 client compares with the last queued frame and resends after 5 seconds as a keepalive.

## The four screens

| Index | Class | Reads | Notes |
|---|---|---|---|
| 0 | `MainScreen` | Metrics snapshot | Temperature, memory, disk, CPU coloured by value, local and public address, uptime, clock. Unavailable values show `N/A` in grey. The cache key is the snapshot plus the minute, so a static system redraws at most once a minute |
| 1 | `SecondaryScreen` | Weather state | Three states: loading, error and data. With stale data after a failure a warning icon shows. A countdown shows the next refresh |
| 2 | `ThirdScreen` | Container list | Header with running over total, then rows with name and uptime. Pages of at most five containers, balanced (six containers make two pages of three), rotating every four seconds. Demo data is dimmed and footed `Demo data` |
| 3 | `FourthScreen` | A GIF file | Frames are resized to 128x128 with nearest neighbour and paced by each frame's duration. The cache key is the index of the GIF frame on show, so a frame that lasts several loop iterations is composed once. A missing or unreadable file shows a placeholder and logs once |

Short press wraps around with modulo. Screens receive their providers through the constructor and never import a concrete provider.

## Display modes

`auto` resolves to `raspberry` on ARM Linux and to `window` everywhere else. Drivers are imported lazily, so `spidev` and `periphery` are only needed in `raspberry` mode and `tkinter` only in `window` mode.

| Mode | Class | Input | Transport |
|---|---|---|---|
| `raspberry` | `ILI9163` | GPIO button through python-periphery | `spidev`, 30 MHz, mode 3, one `writebytes2` per frame, RGB565 big-endian |
| `esp32` | `ESP32WiFiDisplay` | Button on the ESP32, delivered over TCP | JSON lines plus raw RGB565 little-endian, port 8080 by default |
| `window` | `FakeDisplay` | Space bar bound on the Tk root | In-process Tk canvas |

In `esp32` mode the Python side has no button source: the ESP32 short press calls `request_next_screen()`, but its long press only blanks the ESP32 itself and is logged by the client. The display on/off toggle on the Python side exists for the GPIO button and the space bar.

## The ESP32 protocol

TCP, newline-terminated JSON lines, then a binary payload. There is no authentication, so keep the ESP32 on a trusted network.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
sequenceDiagram
  participant P as lcdstats (client)
  participant E as ESP32-C3 (firmware)
  E->>P: handshake: status ready, width, height, RGB565, little, protocol 2
  P->>E: DISPLAY header: length 32768, screen_id, protocol 2
  P->>E: payload in 4096 byte chunks, straight after the header
  E->>P: ok, displayed
  E-->>P: REQUEST_NEXT_SCREEN (button short press)
  E-->>P: REQUEST_STOP_SENDING (button long press)
```

1. On accept the firmware sends `{"status":"ready","code":0,"width":128,"height":128,"format":"RGB565","endianness":"little","protocol":2}`. The client requires `status` ready, `code` 0, positive integer sizes, format `RGB565` and endianness `little`. A different size is accepted with a warning and frames are resized to the device. `protocol` is the version the firmware speaks. It is absent from firmware that predates versions, which means 1, and the client uses the lower of the firmware's version and its own.
2. The client sends `{"command":"DISPLAY","length":N,"screen_id":"screenK","protocol":2}` and a newline, with `N` equal to width times height times 2 (32768). The `protocol` field is sent only when the negotiated version is 2 or higher.
3. With protocol 2 the client sends the payload in 4096 byte chunks right behind the header, and the firmware answers `{"status":"ok","code":0,"message":"displayed","lastScreen":"screenK"}` once the whole frame is on the panel. With protocol 1 the firmware first answers `{"status":"ready","code":0}` and the client sends the payload only then, one extra network round trip per frame.
4. Error codes: 1 bad format, 2 authentication failed (unused), 3 missing fragment, 4 internal error. With protocol 2 an `error` status means the payload may still be on the wire, so the client drops the connection and reconnects instead of retrying on the same stream. The firmware does the same from its side: on a header error (bad length, missing `screen_id`, no frame buffer) from a protocol 2 client, and after an incomplete payload with either protocol, it sends the error and then closes the connection, so leftover payload bytes are never parsed as JSON lines. Closing with unread data can make the TCP stack reset the connection before the error line arrives; the client reconnects either way.

Compatibility: a new client works with firmware from before protocol 2 (it falls back to protocol 1), and a new firmware works with an older client (it sends `ready` to any header that does not announce protocol 2). Upgrading the client and the firmware in either order is safe, and the round trip is saved once both are current.

### Client behaviour

| Item | Value |
|---|---|
| Handshake deadline | 5 s overall, lines capped at 4096 bytes |
| Socket I/O timeout after the handshake | 10 s |
| Wait for `ok` (and for `ready` with protocol 1) | 10 s each |
| Send retries per frame | 3, 0.5 s apart |
| Silence, socket error, codes 1, 2, 4 | Drop the connection and reconnect, never retry on the same stream |
| Code 3 | Warn and retry the frame |
| Reconnect backoff | 1, 2, 5, 10, 15 s, reset only after a connection lasted 5 s |
| Keepalive resend of an unchanged frame | 5 s |
| Close | Black frame, flush up to 3 s, join threads up to 2 s |

`display()` never blocks on the network. It packs the frame, hands it to the sender thread as the single pending frame and returns. A newer frame replaces an unsent one, and frames are dropped while disconnected.

## Threading

| Thread | Daemon | Purpose |
|---|---|---|
| main | no | Render loop, input state machine, Tk pump in window mode, shutdown |
| `poller-metrics` | yes | Host metrics every second |
| `poller-public-ip` | yes | Public address every 300 s (60 s retry), only when enabled |
| `poller-weather` | yes | Weather every 900 s by default (60 s retry) |
| `poller-docker` | yes | Container list every 5 s (15 s retry) |
| `esp32-supervisor`, `esp32-sender`, `esp32-receiver-N` | yes | Connect with backoff, send the pending frame, read firmware commands |

Each real provider publishes a new frozen snapshot under its own lock, and readers take the lock only to copy the reference. The ESP32 client tags every connection with a generation number and its own response queue, so a late event from an old connection cannot tear down a new one. Demo providers have no threads and no locks. Tk is touched only from the main thread.

## Startup and shutdown

Startup: load the configuration, parse the flags, set up logging, resolve the display mode (an `esp32` mode with no host logs a critical message and exits with code 1 before any thread starts), install SIGINT and SIGTERM handlers, then build the input handler, providers, screens, manager and device and enter the loop.

Shutdown triggers are SIGINT, SIGTERM, a closed Tk window, `KeyboardInterrupt` or an exception. The shutdown always runs, each step guarded so an earlier failure does not skip a later one:

1. Clear and close the device first. Docker sends SIGKILL ten seconds after SIGTERM, and the panel must be blank by then.
2. Release the GPIO button line.
3. Stop the providers, waiting at most 0.25 s for each thread. Threads are daemons, so one stuck in a network request cannot hold the process.

Exit code is 0 after a normal stop and 1 after a fatal error.

## Public address lookup

The lookup streams at most 64 bytes from `https://ifconfig.me/ip`, sends `User-Agent: lcdstats`, and accepts only a parseable address. With `LCDSTATS_PUBLIC_IP=false` no thread starts and the screen shows `disabled`.

---

[Back to the README](../README.md) · Next: [HARDWARE.md](HARDWARE.md)
