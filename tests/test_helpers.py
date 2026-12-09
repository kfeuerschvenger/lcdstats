"""Pure helpers: colours, text truncation, RGB565 packing, weather tables, frame composition."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from rendering import compose_frame
from utils.colors import color_by_percent, color_by_temp
from utils.rgb565 import pack_rgb565, rgb565_to_bytes, rgb888_to_rgb565
from views.screen import Screen
from weather_data import CATEGORY_ICONS, ShortNames, WeatherColors, WeatherConditions


class TestColors:
    def test_percent_runs_from_green_to_red(self):
        low, high = color_by_percent(0.0), color_by_percent(1.0)
        assert low[1] > low[0]
        assert high[0] > high[1]

    @pytest.mark.parametrize("value", [-5.0, 2.0, 1e9])
    def test_percent_is_clamped(self, value):
        assert color_by_percent(value) in (color_by_percent(0.0), color_by_percent(1.0))

    def test_every_colour_is_a_valid_rgba(self):
        for p in np.linspace(-1, 2, 31):
            assert all(0 <= channel <= 255 for channel in color_by_percent(float(p)))
        for t in range(-40, 140, 5):
            assert all(0 <= channel <= 255 for channel in color_by_temp(float(t)))

    def test_temperature_gets_warmer_as_it_rises(self):
        cold, idle, hot = color_by_temp(20), color_by_temp(50), color_by_temp(95)
        assert idle[1] > hot[1]
        assert hot[0] >= idle[0] > cold[0]

    def test_temperature_above_max_is_pure_red_pastel(self):
        assert color_by_temp(80.1) == color_by_temp(200.0)

    def test_thresholds_are_configurable(self):
        assert color_by_temp(60, 40, 50, 80) != color_by_temp(60, 40, 70, 90)


class TestTruncateText:
    font = ImageFont.load_default(12)

    def test_short_text_is_untouched(self):
        assert Screen.truncate_text("hi", 100, self.font) == "hi"

    def test_long_text_gets_an_ellipsis_and_fits(self):
        text = "A very long container name that cannot fit"
        result = Screen.truncate_text(text, 60, self.font)
        assert result.endswith("...")
        assert self.font.getlength(result) <= 60
        assert len(result) < len(text)

    def test_nothing_fits(self):
        assert Screen.truncate_text("abcdef", 1, self.font) == "..."

    def test_empty_text(self):
        assert Screen.truncate_text("", 10, self.font) == ""


class TestRgb565:
    @pytest.mark.parametrize(
        ("rgb", "expected"),
        [
            ((255, 0, 0), 0xF800),
            ((0, 255, 0), 0x07E0),
            ((0, 0, 255), 0x001F),
            ((255, 255, 255), 0xFFFF),
            ((0, 0, 0), 0x0000),
            ((127, 127, 127), 0x7BEF),
        ],
    )
    def test_scalar_conversion(self, rgb, expected):
        assert rgb888_to_rgb565(*rgb) == expected

    def test_image_packing_matches_the_scalar_function(self):
        image = Image.new("RGB", (2, 2))
        colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (12, 200, 99)]
        image.putdata(colors)
        packed = pack_rgb565(image)
        assert packed.shape == (2, 2)
        assert packed.dtype == np.uint16
        assert packed.flatten().tolist() == [rgb888_to_rgb565(*c) for c in colors]

    def test_transparency_is_composited_over_black(self):
        image = Image.new("RGBA", (1, 1), (255, 255, 255, 0))
        assert pack_rgb565(image)[0, 0] == 0
        opaque = Image.new("RGBA", (1, 1), (255, 255, 255, 255))
        assert pack_rgb565(opaque)[0, 0] == 0xFFFF

    def test_image_is_resized_to_the_requested_size(self):
        packed = pack_rgb565(Image.new("RGB", (4, 4), (255, 0, 0)), size=(8, 6))
        assert packed.shape == (6, 8)
        assert (packed == 0xF800).all()

    def test_byte_order_is_explicit(self):
        values = np.array([[0xF800, 0x001F]], dtype=np.uint16)
        assert rgb565_to_bytes(values) == bytes([0x00, 0xF8, 0x1F, 0x00])
        assert rgb565_to_bytes(values, big_endian=True) == bytes([0xF8, 0x00, 0x00, 0x1F])


class TestWeatherData:
    conditions = WeatherConditions()

    def test_day_and_night_names_for_clear_sky(self):
        assert self.conditions.get_condition_info(1000, True)["name"] == "Sunny"
        assert self.conditions.get_condition_info(1000, False)["name"] == "Clear"

    def test_night_icons_differ(self):
        assert (
            self.conditions.get_condition_info(1000, True)["icon"]
            != self.conditions.get_condition_info(1000, False)["icon"]
        )

    def test_every_documented_code_is_mapped(self):
        documented = {
            1000, 1003, 1006, 1009, 1030, 1063, 1066, 1069, 1072, 1087, 1114, 1117, 1135, 1147, 1150, 1153,
            1168, 1171, 1180, 1183, 1186, 1189, 1192, 1195, 1198, 1201, 1204, 1207, 1210, 1213, 1216, 1219,
            1222, 1225, 1237, 1240, 1243, 1246, 1249, 1252, 1255, 1258, 1261, 1264, 1273, 1276, 1279, 1282,
        }  # fmt: skip
        assert documented == set(self.conditions.lookup)

    def test_every_entry_has_an_icon(self):
        for _code, (_name, category) in self.conditions.lookup.items():
            assert category in CATEGORY_ICONS

    def test_unknown_code_uses_the_api_text(self):
        info = self.conditions.get_condition_info(4242, True, "Heavy snow flurries")
        assert info["name"] == "Heavy snow flurries"
        assert info["category"] == "snow"

    def test_unknown_code_without_text(self):
        assert self.conditions.get_condition_info(4242, True)["name"] == "Unknown"

    @pytest.mark.parametrize(
        ("text", "category"),
        [
            ("Thundery outbreaks", "thunder"),
            ("Blizzard", "snow"),
            ("Ice pellets", "sleet"),
            ("Light drizzle", "rain"),
            ("Freezing fog", "fog"),
            ("Overcast", "cloudy"),
            ("Clear", "sunny"),
            ("Something else", "default"),
        ],
    )
    def test_colour_category_from_text(self, text, category):
        assert WeatherColors.get_category(text) == category

    def test_short_names(self):
        assert ShortNames.get_short_name("Partly cloudy") == "Part cloudy"
        assert ShortNames.get_short_name("Mist") == "Mist"


class TestComposeFrame:
    class Painter:
        def __init__(self, fill):
            self.fill = fill

        def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
            draw.rectangle((0, 0, 3, 3), fill=self.fill)

    def test_output_is_opaque_rgb_of_the_requested_size(self):
        frame = compose_frame(self.Painter((255, 0, 0, 255)), (16, 8))
        assert frame.mode == "RGB"
        assert frame.size == (16, 8)

    def test_transparent_areas_become_black(self):
        frame = compose_frame(self.Painter((255, 0, 0, 255)), (16, 16))
        assert frame.getpixel((1, 1)) == (255, 0, 0)
        assert frame.getpixel((10, 10)) == (0, 0, 0)

    def test_translucent_pixels_are_blended_over_black(self):
        frame = compose_frame(self.Painter((255, 255, 255, 0)), (8, 8))
        assert frame.getpixel((1, 1)) == (0, 0, 0)
