"""
Resource manager for shared fonts, icons, and other resources.
Centralizes loading and caching of common resources.
"""
from PIL import ImageFont
from typing import Dict, Optional, Union
from config.config import fonts
from logger import get_logger

logger = get_logger('ResourceManager')


class ResourceManager:
    """Singleton class to manage shared resources like fonts and icons."""
    
    _instance: Optional['ResourceManager'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._fonts: Dict[str, Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]] = {}
        self._icon_codes = self._load_icon_codes()
        self._initialized = True
        
        logger.info("Resource manager initialized")
    
    def get_font(
        self, 
        size: int, 
        font_path: Optional[str] = None
    ) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """
        Get a font with the specified size.
        
        Args:
            size: Font size in pixels
            font_path: Optional custom font path. Defaults to main font.
            
        Returns:
            Loaded font object (FreeTypeFont or fallback ImageFont)
        """
        if font_path is None:
            font_path = fonts.MAIN_FONT_PATH
        
        key = f"{font_path}:{size}"
        
        if key not in self._fonts:
            try:
                self._fonts[key] = ImageFont.truetype(font_path, size)
                logger.debug(f"Loaded font: {font_path} (size {size})")
            except Exception as e:
                logger.warning(f"Could not load font {font_path} size {size}: {e}")
                logger.info("Falling back to default font")
                self._fonts[key] = ImageFont.load_default()
        
        return self._fonts[key]
    
    def get_icon_font(
        self, 
        size: int
    ) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """
        Get the icon font with specified size.
        
        Args:
            size: Font size in pixels
            
        Returns:
            Loaded icon font object
        """
        return self.get_font(size, fonts.ICON_FONT_PATH)
    
    @staticmethod
    def _load_icon_codes() -> Dict[str, str]:
        """Load all icon character codes from Line Awesome font."""
        return {
            # System icons
            "temp": chr(63339),
            "mem": chr(62776),
            "disk": chr(63426),
            "cpu": chr(62171),
            "wifi": chr(61931),
            "eth": chr(63382),
            "uptime": chr(62034),
            "time": chr(61463),
            
            # Weather icons
            "location": chr(61505),
            "humidity": chr(61507),
            "wind": chr(63278),
            "cloud": chr(61634),
            "thermometer": chr(62153),
            "clock": chr(61463),
            
            # Weather conditions - Day
            "sunny": chr(61829),
            "clear_day": chr(61829),
            "partly_cloudy_day": chr(63172),
            "cloudy": chr(61634),
            "rain_day": chr(63299),
            "rain_heavy": chr(63296),
            "snow": chr(62172),
            "sleet": chr(63291),
            "thunder": chr(61671),
            "thunder_light": chr(63322),
            "fog": chr(63327),
            
            # Weather conditions - Night
            "clear_night": chr(61830),
            "partly_cloudy_night": chr(63171),
            "rain_night": chr(63292),
            
            # Docker icons
            "docker": chr(61508),
            "running": chr(61452),
            "stopped": chr(61527),
            "paused": chr(61670),
            "warning": chr(61553),
            "unknown": chr(61736),
        }
    
    def get_icon(self, name: str) -> str:
        """
        Get icon character code by name.
        
        Args:
            name: Icon name (e.g., "temp", "cpu")
            
        Returns:
            Character code for the icon
        """
        icon = self._icon_codes.get(name, chr(61736))  # Question mark as default
        if name not in self._icon_codes:
            logger.warning(f"Icon '{name}' not found, using default")
        return icon
    
    def get_all_icons(self) -> Dict[str, str]:
        """Get all available icon codes."""
        return self._icon_codes.copy()


# Create singleton instance for easy access
resources = ResourceManager()