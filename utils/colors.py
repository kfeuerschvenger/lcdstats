"""Pure colour helpers."""

Color = tuple[int, int, int, int]

# Default temperature thresholds in Celsius, mirrored by VisualConfig.
MIN_TEMP = 40.0
IDLE_TEMP = 50.0
MAX_TEMP = 80.0


def _pastel(r: int, g: int) -> Color:
    """Lighten a red and green pair into the display's pastel palette."""
    return ((r + 255) // 2, (g + 255) // 2, 127, 255)


def color_by_percent(p: float) -> Color:
    """
    Colour for a fraction between 0.0 and 1.0: green when low, red when high.

    Values outside the range are clamped.
    """
    p = max(0.0, min(1.0, p))
    return _pastel(int(255 * p), int(255 * (1 - p)))


def color_by_temp(
    t: float,
    min_temp: float = MIN_TEMP,
    idle_temp: float = IDLE_TEMP,
    max_temp: float = MAX_TEMP,
) -> Color:
    """
    Colour for a temperature in Celsius.

    Below ``min_temp`` the colour moves from green towards cyan, between ``min_temp`` and
    ``idle_temp`` from cyan to green, then to red at ``max_temp``.
    """
    min_idle = idle_temp - min_temp
    idle_max = max_temp - idle_temp

    if t < min_temp:
        ratio = (min_temp - max(t, 2 * min_temp - idle_temp)) / min_idle
        r, g = 0, int(255 - 127 * max(0.0, min(1.0, ratio)))
    elif t <= idle_temp:
        r = int(255 * (t - min_temp) / min_idle)
        g = 255
    elif t <= max_temp:
        r = 255
        g = int(255 * (1 - (t - idle_temp) / idle_max))
    else:
        r, g = 255, 0

    return _pastel(r, g)
