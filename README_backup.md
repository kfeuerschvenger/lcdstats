# Raspberry Pi System Monitor LCD Panel

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A multi-mode system monitor for Raspberry Pi with support for:
- **Direct LCD display** (ILI9163 via SPI)
- **ESP32 WiFi display** (remote wireless screen)
- **Windows simulation** (Tkinter GUI for development)

**STL files and photos for the 3D-printed enclosure are available on Thingiverse:** https://www.thingiverse.com/thing:7218125

---

## Motivation

I recently got a Raspberry Pi 5 to set up my own home server. I'm hosting my website on it and have some exciting future projects lined up. I wanted a way to monitor system stats from my desk, so I developed this project to display important information like public IP, local IP, CPU temperature, memory usage, disk usage, and other metrics.

The app supports three display modes:
- **Native LCD**: Direct connection to ILI9163 display on Raspberry Pi
- **ESP32 WiFi**: Wireless streaming to an ESP32-C3 with LCD display
- **Simulation**: Windows development mode with Tkinter window

## 3D-Printed Enclosure (available as STL on Thingiverse)

The project includes a custom 3D-printed enclosure designed by me to make the hardware compact, mountable and tidy. The enclosure package on Thingiverse contains all STL files and photos and is linked above. The enclosure consists of the following parts:

- **Front frame** that holds the 128×128 SPI display securely.
- **Two interchangeable back covers**: one sized for builds with an ESP32-C3 (with a USB-C cutout) and another designed for direct wiring to a Raspberry Pi (with a central hole to route cables to the Pi).
- **Internal ESP32 insert**: a small internal piece that isolates the ESP32 from the display, organizes wiring, and secures the board inside the housing when using the ESP32 option.
- **Clamp system** with matching threaded screw to attach the assembly to a monitor frame.
- **Two arms and a support piece** that snap into the back cover; the arms use a smaller GoPro-style mount (custom-sized) so the screen angle is adjustable and compact.

All STL files, print orientation suggestions and recommended print settings are published on Thingiverse. Use the Thingiverse page to download the ZIP of STL files and the included photos.

## Features

### Real-time Monitoring
- **System Metrics** (Screen 1):
  - Public & Local IP Addresses
  - CPU Usage & Temperature
  - Memory Utilization
  - Disk Space
  - System Uptime
  - Current Time

- **Weather Information** (Screen 2):
  - Current weather conditions
  - Temperature and "feels like"
  - Humidity and wind speed
  - Cloud coverage
  - Location display
  - Auto-refresh every 15 minutes

- **Docker Containers** (Screen 3):
  - Running containers status
  - Container uptime
  - Quick overview of services
  - Real-time updates every 5 seconds

- **Animated Display** (Screen 4):
  - Custom GIF animation support
  - Smooth frame transitions

### Display Features
- **Multi-screen support** with button navigation
- **Three display modes**:
  - Native SPI LCD (ILI9163)
  - WiFi streaming to ESP32
  - Desktop simulation (Windows/Tkinter)
- **Hardware acceleration** for SPI displays
- **Modular architecture**:
  - Screen Management System
  - Hardware Abstraction Layer
  - Input Handling Framework
  - Centralized configuration

## Gallery

> Photos and the full STL set are hosted on Thingiverse (link above).

<img src="https://cdn.thingiverse.com/assets/64/71/57/a7/d0/Imagen_de_WhatsApp_2025-11-30_a_las_19.52.11_606d0086.jpg" alt="Mounted on monitor just chilling" width="400"/>
<img src="https://cdn.thingiverse.com/assets/f3/40/92/27/14/Imagen_de_WhatsApp_2025-11-30_a_las_19.52.12_91d858ae.jpg" alt="Me holding it without support bracket" width="400"/>
<img src="https://cdn.thingiverse.com/assets/f1/e4/e4/e2/ca/Imagen_de_WhatsApp_2025-11-30_a_las_19.52.12_b7621782.jpg" alt="Disconnected message, now it's in english but I'm too lazy to take another photo" width="400"/>

## Display Modes

### 1. Native LCD (Raspberry Pi)
Direct SPI connection to 1.44" 128x128 ILI9163 display. Lowest latency, requires physical wiring.

### 2. ESP32 WiFi Display
Stream display data over WiFi to an ESP32-C3 with attached LCD. Benefits:
- No physical connection required
- Flexible placement
- Can be powered independently
- Same visual output as native mode

### 3. Windows Simulation
Development mode with Tkinter window showing what would appear on the LCD.

## Project Structure

```bash
lcdstats/
├── config/
│   └── config.py                 # Structured configuration with dataclasses
├── devices/
│   ├── device.py                 # Abstract interfaces for display devices
│   ├── fake_display.py           # Tkinter-based simulator for development
│   ├── ILI9163.py                # Native SPI LCD driver (Raspberry Pi)
│   └── esp32_wifi_display.py     # WiFi streaming client for ESP32
├── esp32_display_server/         # ESP32 firmware (Arduino IDE)
│   ├── config.h                  # WiFi & hardware configuration
│   ├── display.h/cpp             # ILI9163 driver for ESP32
│   ├── input.h/cpp               # Button input handling
│   ├── network.h/cpp             # WiFi communication protocol
│   ├── state_manager.h/cpp       # Device state machine
│   ├── progress.h/cpp            # Progress indicator UI component
│   └── esp32_display_server.ino  # Main firmware entry point
├── fonts/                        # Custom TrueType fonts
├── resources/                    # Graphics assets (icons, GIFs)
├── tests/                        # Test suite and validation
├── utils/                        # Utility classes and helpers
│   └── progress_indicator.py     # Circular progress widget
├── views/                        # UI Screen implementations
│   ├── screen.py                 # Base class with common utilities
│   ├── main_screen.py            # System metrics (Screen 1)
│   ├── secondary_screen.py       # Weather information (Screen 2)
│   ├── third_screen.py           # Docker containers (Screen 3)
│   └── fourth_screen.py          # Animated GIF display (Screen 4)
├── logger.py                     # Advanced logging system with colors
├── resource_manager.py           # Singleton for shared resources
├── weather_data.py               # Weather API data mappings
├── data_gatherer.py              # System metrics collection with caching
├── input_handler.py              # Unified input (GPIO + keyboard)
├── screen_manager.py             # Screen state and navigation management
├── stats.py                      # Main application entry point
├── requirements.txt              # Python dependencies (Raspberry Pi)
├── requirements-windows.txt      # Python dependencies (Windows)
├── Dockerfile                    # Docker container configuration
└── docker-compose.yml            # Docker orchestration with environment variables
```

## Architecture Highlights

### Centralized Configuration (`config/config.py`)
Structured configuration system using dataclasses:
- **HardwareConfig**: GPIO pins, SPI settings, screen dimensions
- **AppConfig**: Frame rate, input handling, update intervals
- **APIConfig**: Weather API with environment variable support and validation
- **DockerConfig**: Container monitoring settings
- **DisplayConfig**: ESP32 WiFi and simulation parameters
- **VisualConfig**: Colors, temperature thresholds, animation settings
- **FontConfig**: Font paths and sizes

Some configurations support environment variables for sensitive data and include validation.

### Advanced Logging System (`logger.py`)
Professional logging infrastructure with:
- **ColoredFormatter**: Color-coded console output by log level
- **AppLogger**: Centralized logger management with module prefixes
- **Module-specific loggers**: Each component gets its own logger (e.g., 'DataGatherer', 'ESP32', 'ScreenManager')
- **Configurable levels**: Debug, Info, Warning, Error, Critical
- **Consistent format**: `[LEVEL] [Module] Message` with timestamps

### Resource Management (`resource_manager.py`)
Singleton pattern for efficient resource handling:
- Font caching and reuse across screens
- Centralized icon definitions with Unicode support
- Memory-efficient resource loading
- Thread-safe singleton implementation

### Modular Screen System (`views/screen.py`)
Object-oriented screen architecture:
- **Base Screen class**: Common utilities and helper methods
- **Font helpers**: Centralized font access with size management
- **Icon helpers**: Unicode icon support with shadow effects
- **Color helpers**: Temperature-based and percentage-based color gradients
- **Drawing helpers**: Text truncation, line drawing, screen clearing
- **Consistent interface**: All screens implement `update()` and `draw()` methods

### Input Handling Framework (`input_handler.py`)
Unified input system supporting multiple platforms:
- **GPIO button support**: Hardware button handling with debouncing
- **Keyboard simulation**: Spacebar support for development
- **Press detection**: Short press and long press (3+ seconds) handling
- **Cross-platform**: Automatic detection of Raspberry Pi vs desktop
- **Error resilience**: Graceful fallback when GPIO unavailable

## Hardware Requirements

### Native LCD Setup (Raspberry Pi)
| Component    | Specification                          |
| ------------ | -------------------------------------- |
| Raspberry Pi | Model 3B+/4/5 (Tested on Pi 5)         |
| Display      | 1.44" 128x128 SPI TFT (ILI9163 driver) |
| Button       | Momentary push button (Normally Open)  |

### ESP32 WiFi Display Setup
| Component    | Specification                          |
| ------------ | -------------------------------------- |
| Raspberry Pi | Model 3B+/4/5 (runs Python client)     |
| ESP32        | ESP32-C3 or similar                    |
| Display      | 1.44" 128x128 SPI TFT (ILI9163 driver) |
| Button       | Momentary push button (Normally Open)  |

## Software Dependencies

### Raspberry Pi (Native LCD Mode)
```bash
# Core dependencies
Pillow==10.3.0          # Image processing
numpy==1.26.4           # Array operations
python-periphery==2.4.1 # GPIO control
spidev==3.6             # SPI communication

# Optional dependencies
requests==2.31.0        # Weather API (Screen 2)
docker==7.0.0           # Docker monitoring (Screen 3)
```

### Windows (Development/Simulation)
```bash
# Core dependencies
Pillow==10.3.0          # Image processing
numpy==1.26.4           # Array operations

# Optional dependencies
requests==2.31.0        # Weather API (Screen 2)
docker==7.0.0           # Docker monitoring (Screen 3)
```

**Note**: `tkinter` is included with Python on Windows, no separate installation needed.

## Configuration

### Environment Variables (Recommended)
The application supports environment variables for sensitive configuration:

```bash
# Weather API configuration
export WEATHER_API_KEY="your_api_key_here"
export WEATHER_LOCATION="37.239541,-115.812265"  # Your coordinates
export WEATHER_UPDATE_INTERVAL="900.0"  # 15 minutes

# Logging level
export LOG_LEVEL="INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
```

### Weather API Setup (Optional - for Screen 2)

1. Get a free API key from [WeatherAPI.com](https://www.weatherapi.com/)
2. Set environment variable or edit `config/config.py`:
   ```python
   @dataclass
   class APIConfig:
       WEATHER_API_KEY: str = os.getenv('WEATHER_API_KEY', 'YOUR_API_KEY_HERE')
       WEATHER_LOCATION: str = os.getenv('WEATHER_LOCATION', '37.239541,-115.812265')
       WEATHER_UPDATE_INTERVAL: float = float(os.getenv('WEATHER_UPDATE_INTERVAL', '900.0'))
   ```

### Advanced Customization Options

Edit `config/config.py` to customize behavior:

```python
# Application behavior
@dataclass
class AppConfig:
    FPS: int = 30  # Frames per second
    LONG_PRESS_THRESHOLD: float = 3.0  # seconds for long press
    STARTING_SCREEN_INDEX: int = 0  # which screen to show first
    DATA_UPDATE_INTERVAL: float = 1.0  # seconds between updates

# Temperature thresholds (for color coding)
@dataclass
class VisualConfig:
    MIN_TEMP: float = 40.0    # Below this = blue
    IDLE_TEMP: float = 50.0   # Normal = green  
    MAX_TEMP: float = 80.0    # Above this = red

# Docker monitoring
@dataclass
class DockerConfig:
    CONTAINER_UPDATE_INTERVAL: float = 5.0  # seconds
    MAX_VISIBLE_CONTAINERS: int = 5
    SCROLL_SPEED: float = 10.0  # pixels per second

# Display settings
@dataclass
class DisplayConfig:
    SCALE_FACTOR: int = 1  # Simulation mode scaling
    ESP32_PORT: int = 8080  # WiFi communication port
    ESP32_CHUNK_SIZE: int = 4096  # Data packet size
```

### Logging Configuration

The application includes a sophisticated logging system:

```python
# Enable debug logging
python stats.py --debug

# Or programmatically:
from logger import AppLogger, get_logger
AppLogger.setup(level=logging.DEBUG)
logger = get_logger('MyModule')
logger.info("This will be color-coded and timestamped")
```

**Log Format**: `[LEVEL] [Module] Message`  
**Levels**: DEBUG (cyan), INFO (green), WARNING (yellow), ERROR (red), CRITICAL (magenta)

## Wiring Diagrams

### Native LCD Mode (Raspberry Pi → ILI9163)

| Pin               | Physical Pin | Raspberry Pi   | Function            |
|:-----------------:|:------------:|:--------------:|:--------------------|
| VCC               | Pin 1        | 3.3V Power     | Power supply        |
| GND               | Pin 6        | Ground         | Common ground       |
| SCL               | Pin 23       | GPIO 11 (SCLK) | SPI Clock           |
| SDA               | Pin 19       | GPIO 10 (MOSI) | SPI Data            |
| RES (Reset)       | Pin 22       | GPIO 25        | Display Reset       |
| DC (Data/Command) | Pin 18       | GPIO 24        | Data/Command Select |
| CS                | Pin 29       | GPIO 5         | Chip Select         |
| LED               | Pin 17       | 3.3V Power     | Backlight Power     |
| Button Signal     | Pin 12       | GPIO 18        | Button input        |
| Button Ground     | Pin 9        | Ground         | Button return path  |

### ESP32 WiFi Mode (ESP32-C3 → ILI9163)

| Pin               | ESP32-C3 GPIO | Function            |
|:-----------------:|:-------------:|:--------------------|
| VCC               |     3.3V      | Power supply        |
| GND               |     GND       | Common ground       |
| CS                |    GPIO 7     | Chip Select         |
| RST               |    GPIO 8     | Display Reset       |
| RS                |    GPIO 10    | Data/Command Select |
| SDI               |    GPIO 6     | SPI Data (MOSI)     |
| CLK               |    GPIO 4     | SPI Clock           |
| LED               |     3.3V      | Backlight Power     |
| Button Signal     |    GPIO 2     | Button input        |
| Button Ground     |     GND       | Button return path  |

**Note**: ESP32 button uses internal pull-up, no external resistor needed.

## Installation

### Option 1: Native Installation (Raspberry Pi)

```bash
# 1. Install system dependencies
sudo apt update && sudo apt install -y \
  python3-dev \
  libgpiod-dev \
  libjpeg-dev \
  zlib1g-dev \
  python3-spidev

# 2. Create and activate virtual environment
python3 -m venv stats_env
source stats_env/bin/activate

# 3. Install Python packages
pip install -r requirements.txt

# 4. (Optional) Configure weather API in config.py
# Edit config.py and add your WeatherAPI.com key
```

### Option 2: Docker Installation (Recommended for Raspberry Pi)

**Important Note on Docker Mode:**

When running in Docker, the app **cannot access real system metrics** (CPU temp, memory usage, etc.) because it's isolated in a container. Docker mode is primarily useful for:
- **ESP32 WiFi display**: Stream to remote display (works perfectly)
- **Development/Testing**: Simulated data for UI testing
- **Portability**: Easy deployment without system dependencies

For **native LCD with real metrics**, use native installation (Option 1).

```bash
# Quick start with docker-compose
docker-compose up -d

# Or build and run manually
docker build -t lcdstats .
docker run -d \
  --name lcdstats \
  --network host \
  -e DISPLAY_MODE=esp32 \
  -e ESP32_HOST=192.168.0.199 \
  lcdstats
```

**Docker environment variables:**
- `DISPLAY_MODE`: `window` (default), `esp32`, or `raspberry`
- `ESP32_HOST`: IP address of ESP32 (required for `esp32` mode)

### Option 3: Windows Simulation Setup

```bash
# 1. Create virtual environment
python -m venv stats_env
stats_env\Scripts\activate

# 2. Install dependencies
pip install -r requirements-windows.txt

# 3. (Optional) Configure weather API in config.py
# Edit config.py and add your WeatherAPI.com key
```

### ESP32 Firmware Installation

1. **Install Arduino IDE and ESP32 board support**:
   - Download [Arduino IDE](https://www.arduino.cc/en/software)
   - Go to Tools → Board → Board Manager
   - Search for "esp32" and install "esp32 by Espressif Systems"

2. **Install required libraries**:
   - Go to Tools → Manage Libraries (or Sketch → Include Library → Manage Libraries)
   - Search and install: **ArduinoJson** (by Benoit Blanchon)

3. **Configure WiFi** in `esp32_display_server/config.h`:
   ```cpp
   #define WIFI_SSID "YourNetworkName"
   #define WIFI_PASSWORD "YourPassword"  // Plain text password (to be improved in future releases)
   
   // Optional: Set static IP (recommended)
   #define STATIC_IP_ENABLED true
   #define STATIC_IP_0 192
   #define STATIC_IP_1 168
   #define STATIC_IP_2 0
   #define STATIC_IP_3 199  // Last octet (change as needed)
   ```

4. **Upload firmware**:
   - Connect ESP32 to your computer via USB
   - Open `esp32_display_server/esp32_display_server.ino` in Arduino IDE
   - Select board: **Tools → Board → ESP32 Arduino → ESP32C3 Dev Module**
   - Select port: **Tools → Port → (your COM port or /dev/ttyUSB0)**
   - Click **Upload** button (→)
   - Wait for "Done uploading" message

5. **Verify operation**:
   - Open **Tools → Serial Monitor** (set to 115200 baud)
   - Press the **RESET** button on your ESP32
   - You should see:
     ```
     === ESP32 Display System ===
     Connecting to WiFi....
     WiFi Connected!
     IP Address: 192.168.0.199
     Server started on port 8080
     System ready - State: DISCONNECTED
     ```
   - The LCD should display "Desconectado" with the IP address

6. **Note the IP address** shown on the ESP32 display - you'll need it for the Python client

## Usage

### Command Line Options

```bash
python stats.py [OPTIONS]

Options:
  --display {auto,raspberry,window,esp32}
                                  Display type to use (default: auto)
  --esp32-host TEXT              ESP32 host IP address for WiFi display
  --debug                        Enable debug logging with colored output
  --help                         Show this help message
```

### Native LCD Mode (Direct SPI)
```bash
source stats_env/bin/activate
python stats.py --display raspberry
```

### ESP32 WiFi Mode (Wireless)
```bash
# Make sure ESP32 is powered and showing its IP
source stats_env/bin/activate
python stats.py --display esp32 --esp32-host 192.168.0.199
```

### Docker Mode (ESP32 WiFi)
```bash
# Edit docker-compose.yml with your ESP32 IP, then:
docker-compose up -d

# View logs with color coding
docker-compose logs -f

# Stop
docker-compose down
```

### Windows Simulation Mode
```bash
stats_env\Scripts\activate
python stats.py --display window
```

### Debug Mode
Enable detailed logging for troubleshooting:

```bash
python stats.py --debug
```

This will show:
- Colored log output by level
- Module-specific prefixes
- Detailed error messages with stack traces
- Performance metrics and timing information

### Controls

- **Short press**: Cycle through screens (System → Weather → Docker → Animation)
- **Long press (3 seconds)**: Toggle display on/off (shows progress indicator)
- **Spacebar** (simulation mode): Emulates button press

## Screen Navigation

The display cycles through 4 screens:

1. **System Info** - CPU, memory, disk, network, uptime
2. **Weather** - Current conditions, temperature, humidity, wind
3. **Docker** - Running containers with status and uptime
4. **Animation** - Custom GIF display (configurable in config.py)

## Communication Protocol (ESP32 WiFi Mode)

The Python client and ESP32 communicate over TCP port 8080 using a JSON + binary protocol:

1. **Handshake**: ESP32 sends capabilities (width, height, format)
2. **Display Command**: Client sends JSON header + RGB565 binary payload
3. **Acknowledgment**: ESP32 confirms receipt or requests retransmission
4. **Commands**: ESP32 can request next screen or stop sending

Protocol features:
- Automatic reconnection with exponential backoff
- Fragmentation detection and retry logic
- Error codes for debugging
- Screen ID tracking for synchronization

## Development & Testing

### Running Tests

```bash
python -m lcdstats.tests.test_suite           # Interactive menu
python -m lcdstats.tests.test_suite all       # Run all tests
python -m lcdstats.tests.test_suite image     # Run specific test
```

### Code Quality Features

The project implements several software engineering best practices:

#### **Logging Infrastructure**
- **Centralized logging**: All modules use the same logging system
- **Color-coded output**: Different colors for each log level
- **Module prefixes**: Easy identification of log sources
- **Configurable verbosity**: From DEBUG to CRITICAL levels
- **Performance tracking**: FPS monitoring and timing metrics

#### **Configuration Management**
- **Type-safe configuration**: Dataclasses with type hints
- **Environment variable support**: Sensitive data via .env files
- **Validation**: Automatic configuration validation at startup
- **Logical grouping**: Related settings in structured classes
- **Documentation**: Inline documentation for all settings

#### **Error Handling**
- **Graceful degradation**: Fallbacks when hardware unavailable
- **Detailed error reporting**: Stack traces and context information
- **Resource cleanup**: Proper cleanup in finally blocks
- **Retry logic**: Automatic reconnection for network services

#### **Modular Architecture**
- **Separation of concerns**: Each module has a single responsibility
- **Interface consistency**: Common patterns across components
- **Dependency injection**: Loose coupling between modules
- **Extensibility**: Easy to add new screens and features

### Adding New Screens

To add a new screen to the application:

1. **Create screen class** in `views/`:
```python
from views.screen import Screen
from logger import get_logger

logger = get_logger('MyScreen')

class MyScreen(Screen):
    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int):
        super().__init__(is_raspberry, screen_width, screen_height)
        logger.info("MyScreen initialized")
    
    def update(self, delta: float) -> None:
        # Update screen state
        pass
    
    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        # Draw screen content
        self.draw_icon(draw, 'icon-name', (10, 10), self.DEFAULT_COLOR)
```

2. **Add to screen list** in `stats.py`:
```python
from views.my_screen import MyScreen

screens = [
    MainScreen(...),
    SecondaryScreen(...),
    ThirdScreen(...),
    FourthScreen(...),
    MyScreen(...),  # Add your screen here
]
```

3. **Use logging** for debugging:
```python
logger.debug("Detailed information for debugging")
logger.info("General information about screen state")
logger.warning("Something unexpected but recoverable")
logger.error("Something went wrong")
```

## Troubleshooting

### ESP32 WiFi Display Issues

**Problem**: ESP32 shows "Disconnected" screen  
**Solution**:
- Check WiFi credentials in `config.h` (use plain text password, not PSK hash)
- Verify ESP32 and Raspberry Pi are on same network
- Open Serial Monitor (115200 baud) to check for WiFi errors
- Try power cycling the ESP32 (unplug and plug back in)

**Problem**: Python client cannot connect ("Connection timeout" or "No handshake")  
**Solution**:
- Verify ESP32 is showing "Desconectado" with IP address on screen
- Test connectivity from Raspberry Pi: `ping <esp32-ip>`
- Test TCP port: `nc -zv <esp32-ip> 8080` or `telnet <esp32-ip> 8080`
- Check ESP32 Serial Monitor for errors or crashes
- **Power cycle the ESP32** - unplug and reconnect (common fix!)
- Verify firewall isn't blocking port 8080
- Try re-uploading the firmware with Arduino IDE

**Problem**: Display freezes or shows artifacts  
**Solution**:
- Check SPI connections (loose wires between ESP32 and LCD)
- Reduce SPI frequency in `config.h` if needed (try 20MHz instead of 30MHz)
- Verify power supply stability (use quality USB cable, 5V 1A minimum)
- Check for loose connections on breadboard

**Problem**: ESP32 won't connect to WiFi  
**Solution**:
- Double-check SSID and password in `config.h` (case-sensitive!)
- Ensure WiFi is 2.4GHz (ESP32-C3 doesn't support 5GHz)
- Check if MAC filtering is enabled on your router
- Try disabling static IP (`STATIC_IP_ENABLED false`) to use DHCP
- Open Serial Monitor to see actual error messages

**Problem**: Weather screen or Docker screen shows "No Docker" or error  
**Solution**:
- Weather API key not configured in `config.py`
- Docker daemon not running: `sudo systemctl start docker`
- Docker SDK not installed: `pip install docker`
- Check API key is valid at WeatherAPI.com

**Problem**: Docker container keeps restarting  
**Solution**:
- Check logs: `docker logs lcdstats`
- Common issues:
  - ESP32 not reachable: verify with `ping <esp32-ip>`
  - Wrong ESP32_HOST in docker-compose.yml
  - ESP32 not powered on or firmware not uploaded
- Try rebuilding: `docker-compose down && docker-compose build --no-cache && docker-compose up`

### Docker Mode Issues

**Problem**: Cannot connect to ESP32 from Docker  
**Solution**:
- Verify `network_mode: host` is set in docker-compose.yml
- Test connectivity from host: `ping <esp32-ip>` should work
- Check ESP32_HOST environment variable matches actual ESP32 IP
- Ensure ESP32 is on same network as Raspberry Pi

**Problem**: System metrics show weird/simulated data  
**Solution**:
- Verify `IS_RASPBERRY: "true"` in docker-compose.yml
- Check that privileged mode is enabled
- Verify volumes are mounted: `/sys:/sys:ro` and `/proc:/proc:ro`
- Rebuild container: `docker-compose build --no-cache`

### Native LCD Issues

**Problem**: "No module named 'periphery'"  
**Solution**:
- Install correct package: `pip install python-periphery==2.4.1`
- Old package name was `periphery`, new one is `python-periphery`
- Update requirements.txt if needed

**Problem**: Display doesn't turn on  
**Solution**:
- Check all wiring connections (see wiring diagram)
- Verify SPI is enabled: `sudo raspi-config` → Interface Options → SPI → Enable
- Test with: `ls /dev/spidev*` (should show `/dev/spidev0.0`)
- Check power connections (VCC to 3.3V, not 5V!)

### General Issues

**Problem**: "Permission denied" when accessing GPIO  
**Solution**:
- Add user to gpio group: `sudo usermod -a -G gpio $USER`
- Logout and login again
- Or run with sudo (not recommended for production)

**Problem**: High CPU usage  
**Solution**:
- This is normal during ESP32 streaming (encoding RGB565)
- Reduce FPS in config.py: change `AppConfig.FPS` to lower value (e.g., 20)
- Native LCD mode uses less CPU than WiFi streaming

## Future Improvements

### Recently Implemented
- **Environment Variables**: Sensitive config via environment variables
- **Config Validation**: Automatic configuration validation at startup
- **Advanced Logging**: Color-coded, module-specific logging system
- **Code Quality**: Type hints, dataclasses, error handling improvements
- **Modular Architecture**: Clean separation of concerns and interfaces

### Planned Features
- **Backlight Control**: Move LED to GPIO for programmatic on/off
- **Configurable Timeout**: Settings screen for auto-off timers
- **Brightness Control**: PWM backlight dimming
- **Themes**: Multiple color palettes
- **Animated Transitions**: Smooth screen switching effects
- **ESP32 Battery Support**: Add battery monitoring and low-power modes
- **mDNS Discovery**: Auto-detect ESP32 displays on network
- **Multiple Displays**: Support streaming to multiple ESP32 devices
- **More Screens**: System logs, network traffic, custom dashboards

### Technical Debt
- **WiFi Security**: Improve ESP32 WiFi password handling (currently plain text)
- **Unit Tests**: Expand test coverage for all modules
- **Documentation**: API documentation for developers
- **Performance**: Optimize image encoding for ESP32 streaming
- **Error Recovery**: Better handling of network interruptions

## Code Quality & Best Practices

This project follows professional software engineering standards:

### **Logging Standards**
- **Structured logging**: Consistent format across all modules
- **Level-appropriate messages**: DEBUG for development, INFO for users, ERROR for problems
- **Context preservation**: Error messages include relevant state information
- **Performance awareness**: Debug logging can be disabled without affecting performance

### **Configuration Management**
- **Type safety**: All configuration uses dataclasses with type hints
- **Environment awareness**: Sensitive data loaded from environment variables
- **Validation**: Configuration validated at application startup
- **Documentation**: Every configuration option documented inline

### **Error Handling Philosophy**
- **Graceful degradation**: Application continues running when non-critical components fail
- **Informative errors**: Users get clear error messages with actionable information
- **Developer support**: Debug mode provides detailed technical information
- **Resource safety**: Proper cleanup in all error scenarios

### **Modular Design Principles**
- **Single responsibility**: Each class and module has one clear purpose
- **Loose coupling**: Components interact through well-defined interfaces
- **High cohesion**: Related functionality grouped together
- **Extensibility**: Easy to add new features without modifying existing code

## Credits & Acknowledgments

This project was inspired by [mklements/OLED_Stats](https://github.com/mklements/OLED_Stats) — a great starting point for displaying system info on tiny screens. Big thanks for the spark!

## License

MIT License - see [LICENSE](LICENSE) file for details.
