<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# Hardware

Wiring for the Raspberry Pi and for the ESP32-C3, the hand-written ILI9163 driver, the firmware, and the 3D-printed enclosure. The panel is a 1.44 inch 128x128 SPI TFT with an ILI9163 controller, and either path drives the same one.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
flowchart LR
  subgraph Pi[Raspberry Pi 5]
    APP[stats.py] -->|spidev, SPI0, 30 MHz, mode 3| LCD1[ILI9163 panel]
    BTN1[Button, GPIO 18] --> APP
  end
  subgraph Net[Local network]
    APP2[stats.py, esp32 mode] -->|TCP 8080, JSON plus RGB565| FW[ESP32-C3 firmware]
  end
  FW -->|SPI, 30 MHz, mode 3| LCD2[ILI9163 panel]
  BTN2[Button, GPIO 2] --> FW
```

## Parts

| Part | Notes |
|---|---|
| Raspberry Pi | Developed and used on a Pi 5. Any Pi that runs Python 3.11 and exposes SPI0 should work, but only the Pi 5 has been exercised |
| Panel | 1.44 inch 128x128 SPI TFT, ILI9163 controller, 3.3 V logic |
| ESP32-C3 | Only for the Wi-Fi path. Arduino board setting: ESP32C3 Dev Module |
| Button | One momentary push button, normally open, no external resistor |

Power the panel from 3.3 V, never 5 V.

## Raspberry Pi wiring (direct SPI)

Pin numbers come from `HardwareConfig` and the standard 40-pin header. The SPI data and clock pins are fixed by the SPI0 peripheral and are not in the configuration.

Panel silkscreens vary. This document uses SCL (clock), SDA (data), RES (reset), DC (data or command), CS (chip select) and LED (backlight). The common aliases are SCL, CLK or SCK for the clock, SDA, SDI or MOSI for the data, RES or RST for reset, DC, RS or A0 for data or command, and LED or BL for the backlight.

| Panel pin | Header pin | BCM | Source |
|---|---|---|---|
| VCC | 1 | 3.3 V | Power |
| GND | 6 | Ground | Power |
| SCL | 23 | GPIO 11 (SCLK) | SPI0 |
| SDA | 19 | GPIO 10 (MOSI) | SPI0 |
| RES | 18 | GPIO 24 | `RST_PIN` |
| DC | 22 | GPIO 25 | `DC_PIN` |
| CS | 29 | GPIO 5 | `CS_PIN` |
| LED | 17 | 3.3 V | Always on, no PWM |
| Button signal | 12 | GPIO 18 | `BUTTON_PIN` |
| Button return | 9 | Ground | Common ground |

Notes on the wiring in code:

- Chip select is driven in software through a GPIO line, while the kernel device opened is `/dev/spidev0.0`. The kernel also drives its own CE0 line (GPIO 8) for that device, which this wiring leaves unconnected.
- The button is active low with the internal pull-up enabled. It is polled once per frame (30 Hz) with a 30 ms debounce. A long press is 3 seconds and fires while the button is still held. If `python-periphery` is missing or the GPIO open fails, the app logs the error and keeps running without a button.
- Pins, panel size and rotation are code constants in `config/config.py`. The GPIO chip is overridable through `GPIO_CHIP`, and the window offsets through `PANEL_COLUMN_OFFSET` and `PANEL_ROW_OFFSET`.
- SPI must be enabled for `/dev/spidev0.0` to exist: `raspi-config`, Interface Options, SPI.

### GPIO chip

`GPIO_CHIP` defaults to `/dev/gpiochip0`, the header chip on current kernels. Older Pi 5 kernels expose it as `/dev/gpiochip4`. Check with `ls -l /dev/gpiochip*`. A wrong chip fails at GPIO open: the display raises in its constructor and the button logs an error. The same chip serves the DC, RST, CS and button lines. In Docker, `docker-compose.spi.yml` passes the device and the variable together.

## The ILI9163 driver

[`devices/ILI9163.py`](../devices/ILI9163.py) is written for this project on top of `spidev` and `python-periphery`. No maintained CPython driver for the ILI9163 that runs on a Raspberry Pi through `spidev` was found. What was checked, in December 2026: PyPI, `luma.lcd` and Adafruit CircuitPython RGB Display. This is a statement about that search, not a claim that no driver exists anywhere.

| Item | Value |
|---|---|
| Libraries | `spidev` for SPI, `python-periphery` for DC, RST and CS, `numpy` for buffers |
| SPI | 30 MHz, mode 3, 8 bits per word, MSB first |
| Pixel format | `PIXFMT` 0x3A with 0x05, 16 bits per pixel. RGB565 big-endian on the wire |
| Frame write | Set the window, then one `spi.writebytes2` of 32768 bytes with DC high. `writebytes2` splits buffers larger than the kernel SPI buffer, which `xfer2` cannot do. The tests assert one call per frame |
| Buffers | `front_buffer` and `back_buffer`, `uint16` arrays of shape (height, width) |
| Duplicate frames | `display()` skips a frame equal to the front buffer |
| Rotation | The value is reduced with `int(rotation) % 360`, and the result must be 0, 90, 180 or 270 (so 450 and -90 are accepted). It maps to a MADCTL value with the BGR bit set, and any other result raises `ValueError`. The application passes 0 |
| Windowing | Column and row ranges 0 to 127, shifted by `column_offset` and `row_offset`. Both default to 0, so the default is no offset. Set them with `PANEL_COLUMN_OFFSET` and `PANEL_ROW_OFFSET` (0 to 64), or the constructor arguments of the same names |
| Failure handling | A failed frame is logged at once, then at most one line per 30 s with the count of lost frames. Each consecutive failure doubles the pause before the next write, from 0.5 s up to 10 s. A success logs the recovery and clears the backoff |
| Cleanup | `close()` is idempotent and releases the SPI device and the three GPIO lines. A failure during `__init__` closes what was opened before re-raising |

Initialisation sequence, after a hardware reset (RST low 250 ms, high 300 ms). Each command is followed by a pause in milliseconds:

| Command | Code | Data | Pause |
|---|---|---|---|
| SWRESET | 0x01 | none | 200 |
| SLPOUT | 0x11 | none | 150 |
| PIXFMT | 0x3A | 0x05 | 10 |
| MADCTL | 0x36 | rotation value | 10 |
| FRMCTR1 | 0xB1 | 0x01 0x2C | 10 |
| INVCTR | 0xB4 | 0x07 | 10 |
| PWCTR1 | 0xC0 | 0x0A 0x02 | 10 |
| PWCTR2 | 0xC1 | 0x02 | 10 |
| VMCTR1 | 0xC5 | 0x50 0x5B | 10 |
| VMOFCTR | 0xC7 | 0x27 | 10 |
| GCV | 0xE2 | 0x1D 0x0A 0x09 | 10 |
| CASET | 0x2A | 0x00 0x00 0x00 0x7F | 10 |
| PASET | 0x2B | 0x00 0x00 0x00 0x7F | 10 |
| INVOFF | 0x20 | none | 10 |
| DISPON | 0x29 | none | 150 |

After the sequence the constructor waits 0.5 s and clears the panel to black.

### Window offsets

Many 1.44 inch 128x128 ILI9163 modules have a controller whose RAM is larger than the glass (132x162), so the visible area starts a few pixels in. The firmware was calibrated on such a module and adds a column offset of 2 and a row offset of 3. The Python driver defaults to 0 and 0, which is the behaviour it always had. Which value is right depends on the module, not on the host. Symptoms of a wrong offset are a bright line or noise on one edge and the picture shifted by a few pixels. If the `grid` demo shows that, set `PANEL_COLUMN_OFFSET=2` and `PANEL_ROW_OFFSET=3` and run it again. The driver rejects values outside 0 to 64 and anything that is not a whole number, the same range as the settings. The offsets apply in the panel's native orientation and are meant for rotation 0: at 90 and 270 the MV bit of MADCTL swaps the axes, so a column offset then moves the picture along the other axis. The offsets are not verified on the Pi path yet, see the [roadmap](ROADMAP.md#hardware-validation).

To check orientation and offsets on real hardware, stop the app and run `python -m tools.hardware_demo grid` on the Pi. The tool is described in [TESTING.md](TESTING.md#manual-hardware-demos).

## ESP32-C3 firmware

The sketch in [`esp32_display_server/`](../esp32_display_server/) is an Arduino project for an ESP32-C3. It needs the ESP32 board support from Espressif and the ArduinoJson library, version 6.x: the sketch uses `DynamicJsonDocument`, which is the v6 API. The serial monitor runs at 115200 baud.

| File | Role |
|---|---|
| `esp32_display_server.ino` | `setup()`, `loop()`, state handlers, the disconnected screen, button handlers |
| `config.h` | Pins, SPI, Wi-Fi settings, timings, response codes, colours |
| `display.h`, `display.cpp` | The ILI9163 driver: pins, SPI, init, window, buffer, 5x7 text |
| `network.h`, `network.cpp` | Wi-Fi, the TCP server, the handshake and the protocol |
| `input.h`, `input.cpp` | Button state machine |
| `state_manager.h`, `state_manager.cpp` | Idle, disconnected and connected states and their timeouts |
| `progress.h`, `progress.cpp` | The long-press progress ring |

### Wiring (ESP32-C3)

| Panel pin | ESP32-C3 | Source |
|---|---|---|
| VCC | 3.3 V | Power |
| GND | GND | Power |
| CS | GPIO 7 | `TFT_CS` |
| RES | GPIO 8 | `TFT_RST` |
| DC | GPIO 10 | `TFT_DC` |
| SDA | GPIO 6 | `TFT_MOSI` |
| SCL | GPIO 4 | `TFT_SCLK` |
| LED | 3.3 V | Backlight |
| Button signal | GPIO 2 | `BUTTON_PIN`, `INPUT_PULLUP`, active low |
| Button return | GND | Common ground |

### Settings in `config.h`

| Setting | Value |
|---|---|
| `SPI_FREQUENCY`, `SPI_MODE` | 30000000, `SPI_MODE3` |
| `COLSTART`, `ROWSTART` | 2 and 3, added to every window |
| `SERVER_PORT` | 8080 |
| `LONG_PRESS_THRESHOLD` | 3000 ms |
| `CONNECTION_TIMEOUT` | 30000 ms without data while connected |
| `DISCONNECTED_TIMEOUT` | 180000 ms disconnected before going idle |
| `EXPECTED_PAYLOAD_SIZE` | 128 x 128 x 2 = 32768 |
| `DEBUG_FRAMES` | 0. Set it to 1 to log every frame header, every received frame and every successful response. Connection messages and error responses are always logged |

`config.h` is committed with placeholders for the network name and the password, and with placeholder values for the static address, the gateway, the subnet and the DNS servers. The addresses come from the documentation range 192.0.2.0/24 (RFC 5737) and are not real. Edit it locally and never commit real credentials or your own addresses.

`STATIC_IP_ENABLED` is 0 by default, so the firmware asks the router for an address with DHCP. It is tested by value: set it to 1 to use the static address instead. For a static setup, replace the address (`STATIC_IP_0` to `STATIC_IP_3`), the gateway (`GATEWAY_IP_*`), the subnet (`SUBNET_*`) and the DNS servers (`PRIMARY_DNS_*` and `SECONDARY_DNS_*`) with values valid for your network.

The server is created whenever Wi-Fi is up, including after a reconnect, and the link is maintained in every state, idle included. If the link drops, the firmware closes the client and the server and relies on the built-in auto-reconnect without blocking the loop. Only when the link has been down for `WIFI_FORCE_RECONNECT_AFTER` (30 s) and no association is in progress does it restart the connection by hand, because forcing a reconnect on a short timer can cancel an attempt that is already running. After `WIFI_FORCE_RECONNECT_HARD_CAP` (150 s) down it restarts whatever the status. A failed server bind is retried every `SERVER_RETRY_INTERVAL` (5 s). The address is checked on every pass, and when it changes with DHCP the disconnected screen is redrawn at once with the new one.

### Flashing

1. Install the Arduino IDE and the `esp32` board package by Espressif Systems.
2. Install ArduinoJson 6.x by Benoit Blanchon (the Library Manager offers 7.x by default).
3. Edit the network settings in `esp32_display_server/config.h`: the Wi-Fi name and password. Leave `STATIC_IP_ENABLED` at 0 for DHCP, or set it to 1 and fill in the static values (see above). The device is easier to find if you reserve its address in the router.
4. Open `esp32_display_server.ino`, choose the board ESP32C3 Dev Module and your serial port, and upload.
5. Open the serial monitor at 115200 baud and press reset. You should see the Wi-Fi connection, the assigned address and `Server started on port 8080`. The panel shows the disconnected screen with that address.
6. Set `ESP32_HOST` on the Python side to that address.

Reflashing is required to get the faster frame exchange (protocol 2, which also needs the matching Python client). The firmware advertises its protocol version in the handshake, so a device that is not reflashed keeps working with the current client at the old speed, and a reflashed device keeps working with an older client. Reflash whenever you update the repository and want the per-frame round trip, the direct receive into the display buffer, and the quieter serial output.

### State machine

States are disconnected (the boot state), connected and idle.

- **Disconnected**: accepts clients, redraws the waiting screen with address and uptime every 60 s, and at once when the address changes. When the link drops it redraws at once and shows `--` in place of the address until the link returns. A long press goes to idle with a black screen, a short press does nothing.
- **Connected**: entered on the first valid `DISPLAY` payload. No client, or 30 s without data, goes back to disconnected. A short press sends `REQUEST_NEXT_SCREEN`. A long press sends `REQUEST_STOP_SENDING`, disconnects the client, blanks the screen and goes idle. While the button is held the progress ring is drawn.
- **Idle**: keeps the Wi-Fi link and the server maintained but accepts no client until it wakes. Any press goes to disconnected. After three minutes in disconnected the firmware goes idle on its own without clearing the screen.

The waiting screen text is English: `Disconnected`, `Waiting for`, `client...`, the address, and the uptime.

### Protocol handling

One client at a time, with Nagle's algorithm disabled. The firmware sends the handshake on accept, with `"protocol":2`, reads one JSON line per command, and validates `DISPLAY` against the expected payload size. It answers `ready` only to a header that does not announce protocol 2, so a protocol 2 client sends the payload right behind the header. The payload is read with a 5 s timeout. Three consecutive handler failures disconnect the client, and a health check every 5 s drops a dead one. The payload is received straight into the display buffer, with no per-frame allocation or copy: the wire format is little endian RGB565, which is the native order of the ESP32, and `update()` swaps the bytes for the transfer and swaps them back. A payload that does not arrive in full leaves the buffer torn, so the driver marks it invalid and `update()` does nothing until a complete frame or a full redraw replaces it. The panel keeps the last complete frame in the meantime. The wire format is described in [ARCHITECTURE.md](ARCHITECTURE.md#the-esp32-protocol).

### Differences from the Python driver

| Item | Python `ILI9163.py` | Firmware `display.cpp` |
|---|---|---|
| FRMCTR1 | 0x01 0x2C | 0x00 0x1B |
| VMOFCTR | 0x27 | 0x40 0x8A |
| GCV (0xE2) | sent | not sent |
| NORON (0x13) | not sent | sent |
| SLPOUT pause | 150 ms | 255 ms |
| Window offsets | 0 and 0 by default, configurable | column 2, row 3, fixed in `config.h` |
| Windows in the init sequence | CASET and PASET 0 to 127, no offset | none sent |
| Byte order on the wire | big-endian, built with numpy | the firmware swaps the buffer to big-endian for the transfer and restores it afterwards |

The two initialisation sequences differ in values (FRMCTR1, VMOFCTR), in commands (GCV, NORON) and in pauses. None of these differences is provably equivalent, because they change the frame rate, the contrast voltages and the gamma, so they were left as they are until both are compared on the same panel. The firmware was tuned on one module and the Python driver on another, which is also why the offsets differ.

Known issues in the firmware are tracked in the [roadmap](ROADMAP.md#firmware-hardening).

## The enclosure

A 3D-printed enclosure designed for this project: a front frame that holds the panel, two interchangeable back covers (one for the ESP32-C3 with a USB-C cutout, one with a central hole to route cables to a Pi), an internal insert that isolates and secures the ESP32, and a clamp with a threaded screw to attach the assembly to a monitor frame. Two arms and a support piece snap into the back cover, and the arms use a small custom GoPro-style mount so the angle is adjustable.

The STL files, print orientation notes and settings are on Thingiverse under CC BY-SA 4.0: https://www.thingiverse.com/thing:7218125

---

[Back to the README](../README.md) · Previous: [ARCHITECTURE.md](ARCHITECTURE.md) · Next: [ENVIRONMENT.md](ENVIRONMENT.md)
