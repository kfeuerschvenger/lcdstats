"""
Secondary screen for displaying weather information.
"""

from collections.abc import Hashable

from PIL import Image, ImageDraw

from providers.models import WeatherData, WeatherProvider, WeatherState
from utils.colors import Color
from utils.formatting import format_countdown
from views.screen import Screen, ScreenContext
from weather_data import ShortNames, WeatherColors, WeatherConditions

GREY: Color = (150, 150, 150, 255)
LIGHT_GREY: Color = (170, 170, 170, 255)
WARNING: Color = (255, 150, 50, 255)


class SecondaryScreen(Screen):
    """Weather screen. It draws the latest state published by the weather provider."""

    def __init__(self, context: ScreenContext, weather: WeatherProvider) -> None:
        """Initialize the weather screen."""
        super().__init__(context)
        self.weather = weather

        self.font = self.get_font_medium()
        self.font_small = self.get_font_regular()
        self.icon_font_large = self.get_icon_font_large()
        self.conditions = WeatherConditions()

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the weather screen."""
        state = self.weather.current()
        self.clear_screen(draw)

        if state.data is None:
            if state.error:
                self._draw_error(draw, state)
            else:
                self._draw_loading(draw)
            return

        self._draw_weather(draw, state)

    def cache_key(self) -> Hashable:
        """The weather state plus the countdown text and the loading dots, which move with the clock."""
        state = self.weather.current()
        loading = state.data is None and not state.error
        return (state, self._countdown(state), self._loading_dots() if loading else 0)

    def _draw_weather(self, draw: ImageDraw.ImageDraw, state: WeatherState) -> None:
        data: WeatherData = state.data  # type: ignore[assignment]
        info = self.conditions.get_condition_info(data.condition_code, data.is_day, data.condition_text)
        condition_name = info["name"]
        condition_color = WeatherColors.get_color(WeatherColors.get_category(condition_name))

        # Location header, with a warning icon while the data is stale
        self.draw_icon(draw, "location", (2, 2), self.DEFAULT_COLOR)
        draw.text(
            (22, 3),
            self.truncate_text(data.location, 80, self.font_small),
            font=self.font,
            fill=self.DEFAULT_COLOR,
        )
        if state.error:
            self.draw_icon(draw, "warning", (110, 2), WARNING, font=self.get_icon_font_small())

        self.draw_horizontal_line(draw, 22)

        draw.text((10, 30), chr(info["icon"]), font=self.icon_font_large, fill=condition_color)
        draw.text((50, 30), f"{data.temp_c:.0f}°C", font=self.font, fill=self.color_by_temp(data.temp_c))
        draw.text(
            (85, 31),
            f"F:{data.feelslike_c:.0f}°C",
            font=self.font_small,
            fill=self.color_by_temp(data.feelslike_c),
        )

        short_name = ShortNames.get_short_name(condition_name)
        draw.text(
            (50, 50),
            self.truncate_text(short_name, 70, self.font_small),
            font=self.font_small,
            fill=condition_color,
        )

        self.draw_horizontal_line(draw, 72)
        self._draw_weather_details(draw, data, state)

    def _draw_weather_details(
        self, draw: ImageDraw.ImageDraw, data: WeatherData, state: WeatherState
    ) -> None:
        """Draw humidity, wind, cloud cover and the refresh timer."""
        y = 77
        self.draw_icon(draw, "humidity", (2, y), (100, 150, 255, 255))
        draw.text((22, y), f"{data.humidity}%", font=self.font_small, fill=self.DEFAULT_COLOR)
        self.draw_icon(draw, "wind", (60, y), (200, 200, 255, 255))
        draw.text((80, y), f"{data.wind_kph:.0f} km/h", font=self.font_small, fill=self.DEFAULT_COLOR)

        y += 25
        self.draw_icon(draw, "cloud", (2, y), (180, 180, 180, 255))
        draw.text((22, y), f"{data.cloud}%", font=self.font_small, fill=self.DEFAULT_COLOR)
        self.draw_icon(draw, "clock", (60, y), LIGHT_GREY)
        draw.text((80, y), self._countdown(state), font=self.font_small, fill=LIGHT_GREY)

    def _countdown(self, state: WeatherState) -> str:
        """Time until the next refresh, or a dash when none is scheduled."""
        if state.next_refresh_at is None:
            return "-"
        return format_countdown(state.next_refresh_at - self.context.clock())

    def _draw_error(self, draw: ImageDraw.ImageDraw, state: WeatherState) -> None:
        """Draw an error message. It comes from the provider and never contains the API key."""
        draw.text((10, 40), "Weather Error", font=self.font, fill=(255, 100, 100, 255))
        message = self.truncate_text(state.error or "", 100, self.font_small)
        draw.text((10, 60), message, font=self.font_small, fill=self.DEFAULT_COLOR)
        if state.next_refresh_at is None:
            draw.text((10, 80), "Set WEATHER_API_KEY", font=self.font_small, fill=GREY)
        else:
            draw.text((10, 80), "Retrying...", font=self.font_small, fill=GREY)
            draw.text((10, 100), f"Wait: {self._countdown(state)}", font=self.font_small, fill=GREY)

    def _draw_loading(self, draw: ImageDraw.ImageDraw) -> None:
        """Draw a loading message with animated dots."""
        draw.text((20, 50), "Loading...", font=self.font, fill=self.DEFAULT_COLOR)
        draw.text((20, 70), "Loading" + "." * self._loading_dots(), font=self.font_small, fill=GREY)

    def _loading_dots(self) -> int:
        """How many dots follow the loading text, cycling four times every two seconds."""
        return int(self.context.clock() * 2) % 4
