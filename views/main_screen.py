"""
Main screen for displaying system information.
"""
from PIL import Image, ImageDraw
from dataclasses import dataclass
from typing import Dict, Tuple, Optional

from data_gatherer import DataGatherer
from views.screen import Screen, Color
from config.config import app
from logger import get_logger

logger = get_logger('MainScreen')


@dataclass
class IconConfig:
    """Configuration for icons on the screen."""
    position: Tuple[int, int]
    color: Optional[Color]
    has_effects: bool = True


class MainScreen(Screen):
    """Main screen class for displaying system information."""
    
    TEXT_SHADOW_OFFSET = (1, 1)
    LINE_Y_POSITIONS = [43, 85]

    ICON_CONFIG: Dict[str, IconConfig] = {
        "temp": IconConfig((2, 3), None),
        "mem": IconConfig((67, 3), None),
        "disk": IconConfig((2, 23), None),
        "cpu": IconConfig((67, 23), None),
        "wifi": IconConfig((2, 45), None, False),
        "eth": IconConfig((2, 65), None, False),
        "uptime": IconConfig((2, 87), None, False),
        "time": IconConfig((2, 107), None, False),
    }

    TEXT_POSITIONS = {
        "temp": (19, 3), "mem": (87, 3),
        "disk": (19, 23), "cpu": (87, 23),
        "local_ip": (21, 45), "public_ip": (21, 65),
        "uptime": (21, 87), "time": (21, 107)
    }

    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int) -> None:
        """Initializes the main screen with the given parameters."""
        super().__init__(is_raspberry, screen_width, screen_height)
        
        self.data_gatherer = DataGatherer(is_raspberry)
        
        # Load fonts using parent class helpers
        self.font = self.get_font_medium()
        self.icon_font = self.get_icon_font()
        
        self.last_data_update = 0.0
        self.data: Dict[str, str] = {}
        self.data_values: Dict[str, float] = {}
        
        logger.info("Main screen initialized")
        self.refresh_data()

    def refresh_data(self) -> None:
        """Refreshes the data from the data gatherer."""
        g = self.data_gatherer
        self.data = {
            "public_ip": g.get_public_ip(),
            "local_ip": g.get_local_ip(),
            "cpu": g.get_cpu_usage(),
            "mem": g.get_mem_usage(),
            "disk": g.get_disk_usage(),
            "temp": g.get_temperature(),
            "uptime": g.get_uptime(),
            "time": g.get_systime()
        }
        self.data_values = {
            k: g.get_metric_value(k) 
            for k in ['cpu', 'mem', 'disk', 'temp']
        }
        
        logger.debug(f"Data refreshed - CPU:{self.data['cpu']} Temp:{self.data['temp']} Mem:{self.data['mem']}")

    def update(self, delta: float) -> None:
        """Updates the screen with new data if the interval has passed."""
        self.last_data_update += delta
        if self.last_data_update >= app.DATA_UPDATE_INTERVAL:
            self.last_data_update = 0.0
            self.refresh_data()

    def _calculate_colors(self) -> Dict[str, Color]:
        """Calculate colors for dynamic metrics."""
        return {
            "temp": self.color_by_temp(self.data_values["temp"]),
            "mem": self.color_by_percent(self.data_values["mem"]),
            "disk": self.color_by_percent(self.data_values["disk"]),
            "cpu": self.color_by_percent(self.data_values["cpu"])
        }

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draws the main screen with icons and text."""
        self.clear_screen(draw)
        colors = self._calculate_colors()

        # Draw icons
        for icon, config in self.ICON_CONFIG.items():
            color = colors.get(icon, config.color or self.DEFAULT_COLOR)
            self._draw_icon_with_config(draw, icon, config, color)

        # Draw separator lines
        for y in self.LINE_Y_POSITIONS:
            self.draw_horizontal_line(draw, y)

        # Draw metric values
        for k in ['temp', 'mem', 'disk', 'cpu']:
            draw.text(
                self.TEXT_POSITIONS[k], 
                self.data[k], 
                font=self.font, 
                fill=colors[k]
            )

        # Draw static info
        for k in ['local_ip', 'public_ip', 'uptime', 'time']:
            draw.text(
                self.TEXT_POSITIONS[k], 
                self.data[k], 
                font=self.font, 
                fill=self.DEFAULT_COLOR
            )

    def _draw_icon_with_config(
        self, 
        draw: ImageDraw.ImageDraw, 
        key: str, 
        config: IconConfig, 
        color: Color
    ) -> None:
        """Draws an icon using its configuration."""
        self.draw_icon(
            draw, 
            key, 
            config.position, 
            color,
            shadow=config.has_effects,
            shadow_offset=self.TEXT_SHADOW_OFFSET
        )