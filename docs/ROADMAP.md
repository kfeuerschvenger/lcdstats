<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# Roadmap

What is pending and what is next. Nothing here is promised for a date: it is the foreman's punch list.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
flowchart LR
  A[Firmware hardening] --> B[Hardware validation]
  B --> C[Firmware in CI]
  B --> D[Panel offsets and timings]
  A --> E[Authentication on the protocol]
```

## Firmware hardening

Findings from reading the ESP32 sketch, still to fix:

- **Shared buffer swapped in place.** `display.cpp` swaps the byte order of the shared buffer in `update()`. A later `update()` without a new payload, such as the progress ring being redrawn, would work on bytes that are already swapped.
- **Plain text credentials.** The network password sits in `config.h` in plain text and the protocol has no authentication. A shared secret in the handshake would close that.

## Hardware validation

The Python side is tested without hardware, so these depend on running it on real devices and recording the result:

- Throughput of the 32768 byte `writebytes2` frame at 30 MHz on a Pi 5.
- The chip select wiring: the driver toggles GPIO 5 in software while the kernel also drives CE0 (GPIO 8) for `/dev/spidev0.0`.
- Window offsets: the Python driver now takes `PANEL_COLUMN_OFFSET` and `PANEL_ROW_OFFSET`, default 0, and the firmware uses 2 and 3. Which pair the panel needs on the Pi path, and whether the FRMCTR1, VMOFCTR, GCV and NORON differences between the two init sequences matter, should be confirmed with the `grid` hardware demo.
- The window commands: `set_window` now sends the CASET and PASET parameters as data, with DC high. With offset 0 the window matches what the init sequence already set, so the picture should not move. Confirm on the panel, then try the offsets.
- Firmware Wi-Fi recovery: with the router unplugged and plugged back, in the disconnected and in the idle state, the serial log shows the reconnect and `Server started on port 8080`, and a Python client connects again without a reset. Also check that the disconnected screen shows the new address after a DHCP change, and that the manual restart after `WIFI_FORCE_RECONNECT_AFTER` does not fire while the stack is still associating. Same with `STATIC_IP_ENABLED` set to 0 and to 1.
- Firmware build: the sketch has not been compiled against the current ESP32 Arduino core, 2.x and 3.x both.
- A button press shorter than one frame (33 ms) at 30 Hz polling.
- The unprivileged container opening the SPI and GPIO devices through `group_add`.
- The idle state of the firmware as seen from a Python client (the client times out the handshake and backs off).

## Next

- A firmware compile job in CI.
- Passing `ESP32_PORT`, `WEATHER_UPDATE_INTERVAL` and `LCDSTATS_GIF_PATH` through the compose files.
- A type checker in CI, since the code is annotated but nothing verifies it.
- Handling the ESP32 long press on the Python side, so the display state stays in step.

---

[Back to the README](../README.md) · Previous: [CI.md](CI.md)
