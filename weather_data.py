"""
Weather condition mappings and utilities.
Separated from business logic for maintainability.
"""

Color = tuple[int, int, int, int]

_ICE_PELLETS = "Ice pellets"

# Icon code points (Line Awesome) per category, as (day, night).
CATEGORY_ICONS: dict[str, tuple[int, int]] = {
    "clear": (61829, 61830),
    "partly": (63172, 63171),
    "cloudy": (61634, 61634),
    "fog": (63327, 63327),
    "rain": (63299, 63292),
    "heavy_rain": (63296, 63296),
    "sleet": (63291, 63291),
    "snow": (62172, 62172),
    "thunder": (61671, 61671),
    "thunder_light": (63322, 63322),
}

# Every WeatherAPI.com condition code: (code, name, category). The night name differs only for 1000.
_CONDITIONS: tuple[tuple[int, str, str], ...] = (
    (1000, "Sunny", "clear"),
    (1003, "Partly cloudy", "partly"),
    (1006, "Cloudy", "cloudy"),
    (1009, "Overcast", "cloudy"),
    (1030, "Mist", "fog"),
    (1063, "Patchy rain nearby", "rain"),
    (1066, "Patchy snow nearby", "snow"),
    (1069, "Patchy sleet nearby", "sleet"),
    (1072, "Patchy freezing drizzle nearby", "sleet"),
    (1087, "Thundery outbreaks in nearby", "thunder"),
    (1114, "Blowing snow", "snow"),
    (1117, "Blizzard", "snow"),
    (1135, "Fog", "fog"),
    (1147, "Freezing fog", "fog"),
    (1150, "Patchy light drizzle", "rain"),
    (1153, "Light drizzle", "rain"),
    (1168, "Freezing drizzle", "sleet"),
    (1171, "Heavy freezing drizzle", "sleet"),
    (1180, "Patchy light rain", "rain"),
    (1183, "Light rain", "rain"),
    (1186, "Moderate rain at times", "rain"),
    (1189, "Moderate rain", "rain"),
    (1192, "Heavy rain at times", "heavy_rain"),
    (1195, "Heavy rain", "heavy_rain"),
    (1198, "Light freezing rain", "sleet"),
    (1201, "Moderate or heavy freezing rain", "sleet"),
    (1204, "Light sleet", "sleet"),
    (1207, "Moderate or heavy sleet", "sleet"),
    (1210, "Patchy light snow", "snow"),
    (1213, "Light snow", "snow"),
    (1216, "Patchy moderate snow", "snow"),
    (1219, "Moderate snow", "snow"),
    (1222, "Patchy heavy snow", "snow"),
    (1225, "Heavy snow", "snow"),
    (1237, _ICE_PELLETS, "sleet"),
    (1240, "Light rain shower", "rain"),
    (1243, "Moderate or heavy rain shower", "heavy_rain"),
    (1246, "Torrential rain shower", "heavy_rain"),
    (1249, "Light sleet showers", "sleet"),
    (1252, "Moderate or heavy sleet showers", "sleet"),
    (1255, "Light snow showers", "snow"),
    (1258, "Moderate or heavy snow showers", "snow"),
    (1261, "Light showers of ice pellets", "sleet"),
    (1264, "Moderate or heavy showers of ice pellets", "sleet"),
    (1273, "Patchy light rain with thunder", "thunder_light"),
    (1276, "Moderate or heavy rain with thunder", "thunder"),
    (1279, "Patchy light snow with thunder", "thunder_light"),
    (1282, "Moderate or heavy snow with thunder", "thunder"),
)

_NIGHT_NAMES = {1000: "Clear"}


# Colour category per keyword group. The first group with a keyword in the text wins.
_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("thunder", ("thunder",)),
    ("snow", ("snow", "blizzard")),
    ("sleet", ("sleet", "ice pellet")),
    ("rain", ("rain", "drizzle", "shower")),
    ("fog", ("fog", "mist")),
    ("cloudy", ("cloudy", "overcast")),
    ("sunny", ("sunny", "clear")),
)


class WeatherColors(object):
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
        "default": (255, 255, 255, 255),
    }

    @classmethod
    def get_category(cls, condition_text: str) -> str:
        """Determine the colour category from the condition text."""
        text = condition_text.lower()
        for category, words in _CATEGORY_KEYWORDS:
            if any(word in text for word in words):
                return category
        return "default"

    @classmethod
    def get_color(cls, category: str) -> Color:
        """Get color for a weather category."""
        return cls.COLORS.get(category, cls.COLORS["default"])


# Icon category for condition texts of codes the table does not know, using the same keywords.
_TEXT_TO_ICON_CATEGORY = {
    "thunder": "thunder",
    "snow": "snow",
    "sleet": "sleet",
    "rain": "rain",
    "fog": "fog",
    "cloudy": "cloudy",
    "sunny": "clear",
}


class WeatherConditions(object):
    """Weather condition codes and icon mappings."""

    def __init__(self) -> None:
        """Build the lookup table."""
        self.lookup = {code: (name, category) for code, name, category in _CONDITIONS}

    def get_condition_info(self, code: int, is_day: bool | int, text: str = "") -> dict[str, str | int]:
        """
        Name and icon code point for a condition.

        Unknown codes fall back to ``text`` (the API's own description) and pick an icon from
        its keywords, so a code added by the API still shows something sensible.
        """
        day = bool(is_day)
        entry = self.lookup.get(code)
        if entry:
            name, category = entry
            if not day:
                name = _NIGHT_NAMES.get(code, name)
        else:
            name = text or "Unknown"
            colour_category = WeatherColors.get_category(text)
            category = _TEXT_TO_ICON_CATEGORY.get(colour_category, "clear")
        day_icon, night_icon = CATEGORY_ICONS[category]
        return {"name": name, "icon": day_icon if day else night_icon, "category": category}


class ShortNames(object):
    """Shortened weather condition names for display."""

    MAPPINGS = {
        "Partly cloudy": "Part cloudy",
        "Patchy rain nearby": "Patchy rain",
        "Patchy snow nearby": "Patchy snow",
        "Patchy sleet nearby": "Patchy sleet",
        "Patchy freezing drizzle nearby": "Freeze drizzle",
        "Freezing drizzle": "Freeze drizzle",
        "Thundery outbreaks in nearby": "Thunder poss",
        "Heavy freezing drizzle": "Heavy freeze",
        "Moderate rain at times": "Mod rain",
        "Moderate rain": "Mod rain",
        "Heavy rain at times": "Heavy rain",
        "Light freezing rain": "Freeze rain",
        "Moderate or heavy freezing rain": "Freeze rain",
        "Light sleet showers": "Sleet shower",
        "Moderate or heavy sleet": "Sleet",
        "Moderate or heavy sleet showers": "Sleet shower",
        "Patchy light snow": "Light snow",
        "Patchy moderate snow": "Patchy snow",
        "Patchy heavy snow": "Heavy snow",
        "Light snow showers": "Snow shower",
        "Moderate or heavy snow showers": "Snow shower",
        "Moderate or heavy rain shower": "Rain shower",
        "Torrential rain shower": "Torrent rain",
        "Light showers of ice pellets": _ICE_PELLETS,
        "Moderate or heavy showers of ice pellets": _ICE_PELLETS,
        "Patchy light rain with thunder": "Rain thunder",
        "Moderate or heavy rain with thunder": "Rain thunder",
        "Patchy light snow with thunder": "Snow thunder",
        "Moderate or heavy snow with thunder": "Snow thunder",
    }

    @classmethod
    def get_short_name(cls, name: str) -> str:
        """Get shortened weather name if available."""
        return cls.MAPPINGS.get(name, name)
