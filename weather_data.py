"""
Weather condition mappings and utilities.
Separated from business logic for maintainability.
"""
from typing import Dict, Tuple

Color = Tuple[int, int, int, int]


class WeatherConditions:
    """Weather condition codes and icon mappings."""
    
    # Complete weather condition mapping with codes
    CONDITIONS = [
        {"code": 1000, "day": {"name": "Sunny", "icon": 61829}, "night": {"name": "Clear", "icon": 61830}},
        {"code": 1003, "day": {"name": "Partly cloudy", "icon": 63172}, "night": {"name": "Partly cloudy", "icon": 63171}},
        {"code": 1006, "day": {"name": "Cloudy", "icon": 61634}, "night": {"name": "Cloudy", "icon": 61634}},
        {"code": 1009, "day": {"name": "Overcast", "icon": 61634}, "night": {"name": "Overcast", "icon": 61634}},
        {"code": 1030, "day": {"name": "Mist", "icon": 63327}, "night": {"name": "Mist", "icon": 63327}},
        {"code": 1063, "day": {"name": "Patchy rain", "icon": 63299}, "night": {"name": "Patchy rain", "icon": 63292}},
        {"code": 1066, "day": {"name": "Patchy snow", "icon": 62172}, "night": {"name": "Patchy snow", "icon": 62172}},
        {"code": 1069, "day": {"name": "Patchy sleet", "icon": 63291}, "night": {"name": "Patchy sleet", "icon": 63291}},
        {"code": 1072, "day": {"name": "Freezing drizzle", "icon": 62172}, "night": {"name": "Freezing drizzle", "icon": 62172}},
        {"code": 1087, "day": {"name": "Thunder possible", "icon": 61671}, "night": {"name": "Thunder possible", "icon": 61671}},
        {"code": 1114, "day": {"name": "Blowing snow", "icon": 62172}, "night": {"name": "Blowing snow", "icon": 62172}},
        {"code": 1117, "day": {"name": "Blizzard", "icon": 62172}, "night": {"name": "Blizzard", "icon": 62172}},
        {"code": 1135, "day": {"name": "Fog", "icon": 63327}, "night": {"name": "Fog", "icon": 63327}},
        {"code": 1147, "day": {"name": "Freezing fog", "icon": 63327}, "night": {"name": "Freezing fog", "icon": 63327}},
        {"code": 1180, "day": {"name": "Patchy light rain", "icon": 63299}, "night": {"name": "Patchy light rain", "icon": 63292}},
        {"code": 1183, "day": {"name": "Light rain", "icon": 63299}, "night": {"name": "Light rain", "icon": 63292}},
        {"code": 1192, "day": {"name": "Heavy rain", "icon": 63296}, "night": {"name": "Heavy rain", "icon": 63296}},
        {"code": 1240, "day": {"name": "Light rain shower", "icon": 63299}, "night": {"name": "Light rain shower", "icon": 63292}},
        {"code": 1273, "day": {"name": "Light rain thunder", "icon": 63322}, "night": {"name": "Light rain thunder", "icon": 63322}},
        {"code": 1276, "day": {"name": "Rain thunder", "icon": 61671}, "night": {"name": "Rain thunder", "icon": 61671}},
    ]
    
    def __init__(self):
        """Initialize with lookup dictionary."""
        self.lookup = {cond["code"]: cond for cond in self.CONDITIONS}
    
    def get_condition_info(self, code: int, is_day: int) -> Dict:
        """Get condition information based on code and time of day."""
        condition = self.lookup.get(code)
        if condition:
            return condition["day"] if is_day == 1 else condition["night"]
        return {"name": "Unknown", "icon": 61829}


class WeatherColors:
    """Weather condition color mappings."""
    
    COLORS = {
        "sunny": (255, 220, 100, 255),
        "clear": (255, 220, 100, 255),
        "cloudy": (180, 180, 180, 255),
        "overcast": (150, 150, 150, 255),
        "rain": (100, 150, 255, 255),
        "snow": (220, 240, 255, 255),
        "sleet": (180, 200, 220, 255),
        "thunder": (255, 200, 100, 255),
        "fog": (200, 200, 200, 255),
        "drizzle": (150, 180, 255, 255),
        "default": (255, 255, 255, 255)
    }
    
    @classmethod
    def get_category(cls, condition_text: str, condition_code: int) -> str:
        """Determine weather category for color selection."""
        text_lower = condition_text.lower()
        
        if any(word in text_lower for word in ["thunder", "thundery"]):
            return "thunder"
        elif any(word in text_lower for word in ["snow", "blizzard"]):
            return "snow"
        elif any(word in text_lower for word in ["sleet", "ice pellet"]):
            return "sleet"
        elif any(word in text_lower for word in ["rain", "drizzle", "shower"]):
            return "rain"
        elif any(word in text_lower for word in ["fog", "mist"]):
            return "fog"
        elif any(word in text_lower for word in ["cloudy", "overcast"]):
            return "cloudy"
        elif any(word in text_lower for word in ["sunny", "clear"]):
            return "sunny"
        
        return "default"
    
    @classmethod
    def get_color(cls, category: str) -> Color:
        """Get color for a weather category."""
        return cls.COLORS.get(category, cls.COLORS["default"])


class ShortNames:
    """Shortened weather condition names for display."""
    
    MAPPINGS = {
        "Partly cloudy": "Part cloudy",
        "Patchy rain possible": "Patchy rain",
        "Patchy snow possible": "Patchy snow",
        "Freezing drizzle": "Freeze drizzle",
        "Thundery outbreaks possible": "Thunder poss",
        "Heavy freezing drizzle": "Heavy freeze",
        "Moderate rain at times": "Mod rain",
        "Moderate rain": "Mod rain",
        "Heavy rain at times": "Heavy rain",
        "Light freezing rain": "Freeze rain",
        "Moderate or heavy freezing rain": "Freeze rain",
        "Moderate or heavy sleet": "Sleet",
        "Patchy light snow": "Light snow",
        "Patchy moderate snow": "Patchy snow",
        "Moderate or heavy rain shower": "Rain shower",
        "Torrential rain shower": "Torrent rain",
        "Patchy light rain with thunder": "Rain thunder",
        "Moderate or heavy rain with thunder": "Rain thunder",
    }
    
    @classmethod
    def get_short_name(cls, name: str) -> str:
        """Get shortened weather name if available."""
        return cls.MAPPINGS.get(name, name)