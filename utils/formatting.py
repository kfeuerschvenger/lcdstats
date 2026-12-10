"""Pure text formatting helpers shared by the screens and the providers."""

from datetime import datetime, timedelta

NOT_AVAILABLE = "N/A"


def format_percent(fraction: float | None, decimals: int = 1) -> str:
    """Format a 0.0 to 1.0 fraction as a percentage, N/A when unavailable."""
    if fraction is None:
        return NOT_AVAILABLE
    return f"{fraction * 100:.{decimals}f}%"


def format_temperature(celsius: float | None) -> str:
    """Format degrees Celsius with one decimal, N/A when unavailable."""
    if celsius is None:
        return NOT_AVAILABLE
    return f"{celsius:.1f}°C"


def format_uptime(seconds: float | None) -> str:
    """Format a duration as ``1d 3h 20m``, dropping the leading units that are zero."""
    if seconds is None:
        return NOT_AVAILABLE
    total_minutes = int(max(0.0, seconds) // 60)
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)
    if days:
        text = f"{days}d {hours}h {minutes}m"
    elif hours:
        text = f"{hours}h {minutes}m"
    else:
        text = f"{minutes}m"
    return text


def format_timezone_clock(now: datetime) -> str:
    """
    Format an aware datetime as ``HH:MM GMT+5:30``.

    Zones that are not a whole number of hours from UTC keep their minutes.
    """
    offset = now.utcoffset() or timedelta(0)
    total_minutes = int(offset.total_seconds() // 60)
    sign = "-" if total_minutes < 0 else "+"
    hours, minutes = divmod(abs(total_minutes), 60)
    zone = f"GMT{sign}{hours}" + (f":{minutes:02d}" if minutes else "")
    return f"{now:%H:%M} {zone}"


def format_countdown(seconds: float) -> str:
    """Format a number of seconds as ``m:ss``."""
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def format_container_uptime(elapsed: timedelta) -> str:
    """Format how long a container has been running, using its two largest units."""
    seconds = max(0, int(elapsed.total_seconds()))
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
