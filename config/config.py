"""
Central configuration file for LCD Stats application.
Contains all business logic configurations and constants.
"""
from dataclasses import dataclass
from logger import get_logger
from typing import Tuple
import os

logger = get_logger('Configuration')

# =============================================================================
# HARDWARE CONFIGURATION
# =============================================================================

@dataclass
class HardwareConfig:
    """Hardware-related configuration."""
    # GPIO Configuration
    BUTTON_PIN: int = 18  # BCM numbering
    
    # Display Configuration
    SCREEN_WIDTH: int = 128
    SCREEN_HEIGHT: int = 128
    SCREEN_ROTATE: int = 0
    
    # SPI Configuration (for ILI9163)
    SPI_BUS: int = 0
    SPI_DEVICE: int = 0
    DC_PIN: int = 25
    RST_PIN: int = 24
    CS_PIN: int = 5


# =============================================================================
# APPLICATION CONFIGURATION
# =============================================================================

@dataclass
class AppConfig:
    """Application behavior configuration."""
    # Frame rate
    FPS: int = 30
    
    # Input handling
    LONG_PRESS_THRESHOLD: float = 3.0  # seconds
    
    # Starting screen
    STARTING_SCREEN_INDEX: int = 0
    
    # Data gathering
    DATA_UPDATE_INTERVAL: float = 1.0  # seconds
    HEAVY_GATHER_INTERVAL: float = 300.0  # seconds (for cached operations)


# =============================================================================
# API CONFIGURATION
# =============================================================================

@dataclass
class APIConfig:
    """External API configuration."""
    # Weather API
    WEATHER_API_URL: str = "https://api.weatherapi.com/v1/current.json"
    # Empty values (as passed through by docker-compose) fall back to the defaults
    WEATHER_API_KEY: str = os.getenv('WEATHER_API_KEY') or 'YOUR_API_KEY_HERE'
    WEATHER_LOCATION: str = os.getenv('WEATHER_LOCATION') or '37.239541, -115.812265'     # Your coordinates
    WEATHER_UPDATE_INTERVAL: float = float(os.getenv('WEATHER_UPDATE_INTERVAL', '900.0')) # 15 minutes

    def validate(self) -> bool:
        """Validate API configuration."""
        if self.WEATHER_API_KEY == 'YOUR_API_KEY_HERE':
            logger.warning("Weather API key not configured")
            return False
        if not self.WEATHER_LOCATION:
            logger.error("Weather location not configured")
            return False
        return True

# =============================================================================
# DOCKER CONFIGURATION
# =============================================================================

@dataclass
class DockerConfig:
    """Docker monitoring configuration."""
    CONTAINER_UPDATE_INTERVAL: float = 5.0  # seconds
    MAX_VISIBLE_CONTAINERS: int = 5
    SCROLL_SPEED: float = 10.0  # pixels per second


# =============================================================================
# DISPLAY CONFIGURATION
# =============================================================================

@dataclass
class DisplayConfig:
    """Display-related configuration for FakeDisplay and ESP32."""
    # Fake Display (Tkinter)
    SCALE_FACTOR: int = 1 # 1 = real size, 2 = double size for better visibility
    BACKGROUND_COLOR: str = "#FFFFFF"
    CLEAR_COLOR: Tuple[int, int, int] = (0, 0, 0)
    
    # ESP32 WiFi Display
    ESP32_PORT: int = 8080
    ESP32_CHUNK_SIZE: int = 4096
    ESP32_RECONNECT_INDEFINITELY: bool = True


# =============================================================================
# VISUAL CONFIGURATION
# =============================================================================

@dataclass
class VisualConfig:
    """Visual styling configuration."""
    # Colors (RGBA)
    DEFAULT_COLOR: Tuple[int, int, int, int] = (255, 255, 255, 255)
    
    # Temperature thresholds and colors
    MIN_TEMP: float = 40.0
    IDLE_TEMP: float = 50.0
    MAX_TEMP: float = 80.0
    
    # Progress indicator
    PROGRESS_OUTER_RADIUS: int = 12
    PROGRESS_INNER_RADIUS: int = 8
    PROGRESS_MARGIN: int = 10
    PROGRESS_OUTLINE_WIDTH: int = 2
    PROGRESS_GLOW_STEPS: int = 3
    PROGRESS_BG_COLOR: Tuple[int, int, int, int] = (30, 30, 30, 100)
    PROGRESS_START_COLOR: Tuple[int, int, int] = (255, 0, 0)  # Red
    PROGRESS_END_COLOR: Tuple[int, int, int] = (0, 255, 0)    # Green
    
    # Animation
    GIF_DEFAULT_PATH: str = "./resources/psyduck.gif"
    GIF_DEFAULT_FRAME_DURATION_MS: int = 100


# =============================================================================
# FONT CONFIGURATION
# =============================================================================

@dataclass
class FontConfig:
    """Font paths and sizes."""
    # Font paths
    MAIN_FONT_PATH: str = 'fonts/PixelOperator.ttf'
    ICON_FONT_PATH: str = 'fonts/lineawesome-webfont.ttf'
    
    # Font sizes
    FONT_SIZE_SMALL: int = 12
    FONT_SIZE_REGULAR: int = 14
    FONT_SIZE_MEDIUM: int = 16
    FONT_SIZE_LARGE: int = 18
    FONT_SIZE_XLARGE: int = 32


# =============================================================================
# SINGLETON INSTANCES
# =============================================================================

# Create singleton instances for easy access
hardware = HardwareConfig()
app = AppConfig()
api = APIConfig()
docker = DockerConfig()
display = DisplayConfig()
visual = VisualConfig()
fonts = FontConfig()

if not api.validate():
    logger.warning("API configuration validation failed - some features may not work")