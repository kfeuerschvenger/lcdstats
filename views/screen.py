"""
Base screen class with shared utilities and resources.
"""
from PIL import Image, ImageDraw, ImageFont
from typing import Tuple, Optional, Union
from resource_manager import resources
from config.config import visual, fonts

Color = Tuple[int, int, int, int]


class Screen:
    """Base class for screens in the application."""

    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int) -> None:
        """Initialize the screen with the given parameters."""
        self.is_raspberry = is_raspberry
        self.screen_width = screen_width
        self.screen_height = screen_height
        
        # Shared visual constants
        self.DEFAULT_COLOR = visual.DEFAULT_COLOR

    def update(self, delta: float) -> None:
        """Update the screen. This method should be overridden by subclasses."""
        pass

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the screen. This method should be overridden by subclasses."""
        pass
    
    # =============================================================================
    # FONT HELPERS
    # =============================================================================
    
    def get_font_small(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get small font."""
        return resources.get_font(fonts.FONT_SIZE_SMALL)
    
    def get_font_regular(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get regular font."""
        return resources.get_font(fonts.FONT_SIZE_REGULAR)
    
    def get_font_medium(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get medium font."""
        return resources.get_font(fonts.FONT_SIZE_MEDIUM)
    
    def get_icon_font(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get regular icon font."""
        return resources.get_icon_font(fonts.FONT_SIZE_LARGE)
    
    def get_icon_font_small(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get small icon font."""
        return resources.get_icon_font(fonts.FONT_SIZE_REGULAR)
    
    def get_icon_font_large(self) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        """Get large icon font."""
        return resources.get_icon_font(fonts.FONT_SIZE_XLARGE)
    
    # =============================================================================
    # ICON HELPERS
    # =============================================================================
    
    def get_icon(self, name: str) -> str:
        """Get icon character code by name."""
        return resources.get_icon(name)
    
    # =============================================================================
    # COLOR HELPERS
    # =============================================================================
    
    @staticmethod
    def color_by_percent(p: float) -> Color:
        """
        Calculate color based on percentage (0.0 to 1.0).
        Returns gradient from green (low) to red (high).
        
        Args:
            p: Percentage value between 0.0 and 1.0
            
        Returns:
            RGBA color tuple
        """
        p = max(0.0, min(1.0, p))
        r = int(255 * p)
        g = int(255 * (1 - p))
        return ((r + 255) // 2, (g + 255) // 2, 127, 255)
    
    @staticmethod
    def color_by_temp(t: float) -> Color:
        """
        Calculate color based on temperature.
        
        Args:
            t: Temperature in Celsius
            
        Returns:
            RGBA color tuple
        """
        min_idle = visual.IDLE_TEMP - visual.MIN_TEMP
        idle_max = visual.MAX_TEMP - visual.IDLE_TEMP

        if t < visual.MIN_TEMP:
            ratio = (visual.MIN_TEMP - max(t, 2 * visual.MIN_TEMP - visual.IDLE_TEMP)) / min_idle
            r, g = 0, int(255 - 127 * max(0.0, min(1.0, ratio)))
        elif t <= visual.IDLE_TEMP:
            r = int(255 * (t - visual.MIN_TEMP) / min_idle)
            g = 255
        elif t <= visual.MAX_TEMP:
            r = 255
            g = int(255 * (1 - (t - visual.IDLE_TEMP) / idle_max))
        else:
            r, g = 255, 0

        return ((r + 255) // 2, (g + 255) // 2, 127, 255)
    
    # =============================================================================
    # DRAWING HELPERS
    # =============================================================================
    
    def draw_icon(
        self, 
        draw: ImageDraw.ImageDraw, 
        icon_name: str, 
        pos: Tuple[int, int], 
        color: Color,
        font: Optional[Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]] = None,
        shadow: bool = False,
        shadow_offset: Tuple[int, int] = (1, 1)
    ) -> None:
        """
        Draw an icon at the specified position.
        
        Args:
            draw: ImageDraw object
            icon_name: Name of the icon to draw
            pos: (x, y) position
            color: RGBA color tuple
            font: Optional custom font (defaults to icon font)
            shadow: Whether to draw a shadow effect
            shadow_offset: Shadow offset (x, y)
        """
        if font is None:
            font = self.get_icon_font()
        
        icon_char = self.get_icon(icon_name)
        
        if shadow:
            shadow_pos = (pos[0] + shadow_offset[0], pos[1] + shadow_offset[1])
            shadow_color = (*color[:3], 60)
            draw.text(shadow_pos, icon_char, font=font, fill=shadow_color)
        
        draw.text(pos, icon_char, font=font, fill=color)
    
    def draw_horizontal_line(
        self, 
        draw: ImageDraw.ImageDraw, 
        y: int, 
        color: Optional[Color] = None
    ) -> None:
        """
        Draw a horizontal line across the screen.
        
        Args:
            draw: ImageDraw object
            y: Y coordinate of the line
            color: Line color (defaults to DEFAULT_COLOR)
        """
        if color is None:
            color = self.DEFAULT_COLOR
        draw.line([(0, y), (self.screen_width, y)], fill=color)
    
    def clear_screen(self, draw: ImageDraw.ImageDraw) -> None:
        """Clear the screen with black color."""
        draw.rectangle((0, 0, self.screen_width, self.screen_height), outline=0, fill=0)
    
    @staticmethod
    def truncate_text(
        text: str, 
        max_width: int, 
        font: Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]
    ) -> str:
        """
        Truncate text with ellipsis if it exceeds max width.
        
        Args:
            text: Text to truncate
            max_width: Maximum width in pixels
            font: Font to use for measurement
            
        Returns:
            Truncated text with ellipsis if needed
        """
        if font.getlength(text) <= max_width:
            return text

        for i in range(len(text), 0, -1):
            truncated = text[:i] + "..."
            if font.getlength(truncated) <= max_width:
                return truncated

        return "..."