"""
Secondary screen for displaying weather information.
"""
from PIL import Image, ImageDraw
import requests
import time
from typing import Dict, Optional

from views.screen import Screen, Color
from config.config import api
from weather_data import WeatherConditions, WeatherColors, ShortNames
from logger import get_logger

logger = get_logger('Weather')


class SecondaryScreen(Screen):
    """Secondary screen class for displaying weather information."""

    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int) -> None:
        """Initializes the weather screen with the given parameters."""
        super().__init__(is_raspberry, screen_width, screen_height)

        # Load fonts using parent class helpers
        self.font = self.get_font_medium()
        self.font_small = self.get_font_regular()
        self.icon_font = self.get_icon_font()
        self.icon_font_large = self.get_icon_font_large()

        self.last_weather_update = 0.0
        self.weather_data: Optional[Dict] = None
        self.error_message: Optional[str] = None
        self._force_update = True

        # Weather condition mapping
        self.weather_conditions = WeatherConditions()

        logger.info("Weather screen initialized")

    def _fetch_weather(self) -> Optional[Dict]:
        """Fetches weather data from the API using the requests library."""
        try:
            logger.debug("Fetching weather data from API")

            params = {
                'key': api.WEATHER_API_KEY,
                'q': api.WEATHER_LOCATION
            }

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }

            response = requests.get(
                api.WEATHER_API_URL,
                params=params,
                headers=headers,
                timeout=10
            )

            response.raise_for_status()
            data = response.json()

            location = data.get('location', {}).get('name', 'Unknown')
            temp = data.get('current', {}).get('temp_c', 'N/A')
            logger.info(f"Weather fetched: {location}, {temp}°C")

            return data

        except requests.exceptions.Timeout:
            self.error_message = "API Timeout"
            logger.error("Weather API timeout")
            return None
        except requests.exceptions.HTTPError as e:
            self.error_message = f"HTTP Error: {e.response.status_code}"
            logger.error(f"Weather API HTTP error: {e.response.status_code}")
            return None
        except requests.exceptions.RequestException as e:
            self.error_message = f"Network Error: {str(e)[:50]}"
            logger.error(f"Weather API request failed: {e}")
            return None
        except Exception as e:
            self.error_message = "Parse error"
            logger.error(f"Failed to parse weather data: {e}")
            return None

    def _get_condition_info(self, condition_code: int, is_day: int) -> Dict:
        """Get condition information based on code and time of day."""
        return self.weather_conditions.get_condition_info(condition_code, is_day)

    def _get_condition_color(self, condition_text: str, condition_code: int) -> Color:
        """Get color for weather condition."""
        category = WeatherColors.get_category(condition_text, condition_code)
        return WeatherColors.get_color(category)

    def update(self, delta: float) -> None:
        """Updates the weather data if the interval has passed."""
        self.last_weather_update += delta

        if self._force_update or self.last_weather_update >= api.WEATHER_UPDATE_INTERVAL:
            if self._force_update:
                logger.debug("Force update triggered")
            else:
                logger.debug("Update interval reached")

            self._force_update = False
            self.last_weather_update = 0.0
            self.weather_data = self._fetch_weather()

            if self.weather_data:
                self.error_message = None

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draws the weather screen."""
        self.clear_screen(draw)

        if self.error_message:
            self._draw_error(draw, self.error_message)
            return

        if not self.weather_data:
            self._draw_loading(draw)
            return

        try:
            location = self.weather_data.get("location", {})
            current = self.weather_data.get("current", {})

            condition_code = current.get("condition", {}).get("code", 1000)
            is_day = current.get("is_day", 1)
            condition_info = self._get_condition_info(condition_code, is_day)
            condition_name = condition_info["name"]
            icon_code = condition_info["icon"]

            condition_color = self._get_condition_color(condition_name, condition_code)
            temp = current.get("temp_c", 0)
            temp_color = self.color_by_temp(temp)

            # Location header
            location_name = location.get("name", "Unknown")
            truncated_loc = self.truncate_text(location_name, 80, self.font_small)
            self.draw_icon(draw, "location", (2, 2), self.DEFAULT_COLOR)
            draw.text((22, 3), truncated_loc, font=self.font, fill=self.DEFAULT_COLOR)

            # Separator line
            self.draw_horizontal_line(draw, 22)

            # Weather icon
            draw.text((10, 30), chr(icon_code), font=self.icon_font_large, fill=condition_color)

            # Temperature
            temp_text = f"{temp:.0f}°C"
            draw.text((50, 30), temp_text, font=self.font, fill=temp_color)

            # Feels like
            feelslike = current.get("feelslike_c", temp)
            feels_text = f"F:{feelslike:.0f}°C"
            draw.text((85, 31), feels_text, font=self.font_small, fill=self.color_by_temp(feelslike))

            # Condition text
            short_name = ShortNames.get_short_name(condition_name)
            cond_text = self.truncate_text(short_name, 70, self.font_small)
            draw.text((50, 50), cond_text, font=self.font_small, fill=condition_color)

            # Separator
            self.draw_horizontal_line(draw, 72)

            # Weather details
            self._draw_weather_details(draw, current)

        except Exception as e:
            logger.error(f"Error drawing weather screen: {e}")
            self._draw_error(draw, f"Draw error: {str(e)[:15]}")

    def _draw_weather_details(self, draw: ImageDraw.ImageDraw, current: Dict) -> None:
        """Draw humidity, wind, cloud, and update timer."""
        y_pos = 77

        # Humidity
        humidity = current.get("humidity", 0)
        self.draw_icon(draw, "humidity", (2, y_pos), (100, 150, 255, 255))
        draw.text((22, y_pos), f"{humidity}%", font=self.font_small, fill=self.DEFAULT_COLOR)

        # Wind
        wind_kph = current.get("wind_kph", 0)
        self.draw_icon(draw, "wind", (60, y_pos), (200, 200, 255, 255))
        draw.text((80, y_pos), f"{wind_kph:.0f} km/h", font=self.font_small, fill=self.DEFAULT_COLOR)

        y_pos += 25

        # Cloud coverage
        cloud = current.get("cloud", 0)
        self.draw_icon(draw, "cloud", (2, y_pos), (180, 180, 180, 255))
        draw.text((22, y_pos), f"{cloud}%", font=self.font_small, fill=self.DEFAULT_COLOR)

        # Update timer
        time_until_update = max(0, api.WEATHER_UPDATE_INTERVAL - self.last_weather_update)
        minutes = int(time_until_update / 60)
        seconds = int(time_until_update % 60)
        self.draw_icon(draw, "clock", (60, y_pos), (170, 170, 170, 255))
        draw.text((80, y_pos), f"{minutes}:{seconds:02d}", font=self.font_small, fill=(170, 170, 170, 255))

    def _draw_error(self, draw: ImageDraw.ImageDraw, message: str) -> None:
        """Draws an error message."""
        draw.text((10, 40), "Weather Error", font=self.font, fill=(255, 100, 100, 255))
        error_text = self.truncate_text(message, 100, self.font_small)
        draw.text((10, 60), error_text, font=self.font_small, fill=self.DEFAULT_COLOR)
        draw.text((10, 80), "Retrying...", font=self.font_small, fill=(150, 150, 150, 255))

        time_until_retry = max(0, api.WEATHER_UPDATE_INTERVAL - self.last_weather_update)
        minutes = int(time_until_retry / 60)
        seconds = int(time_until_retry % 60)
        draw.text((10, 100), f"Wait: {minutes}:{seconds:02d}", font=self.font_small, fill=(150, 150, 150, 255))

    def _draw_loading(self, draw: ImageDraw.ImageDraw) -> None:
        """Draws a loading message with animation."""
        draw.text((20, 50), "Loading...", font=self.font, fill=self.DEFAULT_COLOR)
        dots = int(time.time() * 2) % 4
        loading_text = "Loading" + "." * dots
        draw.text((20, 70), loading_text, font=self.font_small, fill=(150, 150, 150, 255))