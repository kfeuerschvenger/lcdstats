"""Real system metrics read from /proc and /sys, no subprocesses."""

import contextlib
import ipaddress
import shutil
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import requests

from config.config import APIConfig, AppConfig
from logger import get_logger
from providers.models import MetricsSnapshot
from providers.poller import Poller

logger = get_logger("Metrics")

LOCAL_IP_REFRESH_SECONDS = 30.0
PUBLIC_IP_USER_AGENT = "lcdstats"
MAX_PUBLIC_IP_RESPONSE = 64

# (idle, total) jiffies
CpuTimes = tuple[int, int]


# =============================================================================
# PARSERS (pure functions, tested against fixture content)
# =============================================================================


def _cpu_times_from_fields(fields: list[str]) -> CpuTimes | None:
    """Turn the counters of a ``cpu`` line into (idle, total), None when they are malformed."""
    try:
        values = [int(v) for v in fields]
    except ValueError:
        return None
    if len(values) < 5:
        return None
    # Idle is idle + iowait, and guest time is already counted in user
    return values[3] + values[4], sum(values[:8])


def parse_cpu_times(stat_text: str) -> CpuTimes | None:
    """Return (idle, total) jiffies from the aggregate ``cpu`` line of /proc/stat."""
    for line in stat_text.splitlines():
        if line.startswith("cpu "):
            return _cpu_times_from_fields(line.split()[1:])
    return None


def cpu_fraction(previous: CpuTimes, current: CpuTimes) -> float | None:
    """CPU busy fraction between two samples, None when no time elapsed."""
    total = current[1] - previous[1]
    if total <= 0:
        return None
    idle = current[0] - previous[0]
    return min(1.0, max(0.0, 1.0 - idle / total))


def parse_mem_fraction(meminfo_text: str) -> float | None:
    """Used memory fraction from /proc/meminfo, based on MemAvailable."""
    fields: dict[str, int] = {}
    for line in meminfo_text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            fields[key] = int(parts[0])
    total = fields.get("MemTotal")
    available = fields.get("MemAvailable", fields.get("MemFree"))
    if not total or available is None:
        return None
    return min(1.0, max(0.0, 1.0 - available / total))


def parse_temperature(text: str) -> float | None:
    """Degrees Celsius from a thermal zone file that reports millidegrees."""
    try:
        return int(text.strip()) / 1000.0
    except ValueError:
        return None


def parse_uptime_seconds(text: str) -> float | None:
    """Uptime in seconds from /proc/uptime."""
    try:
        return float(text.split()[0])
    except (ValueError, IndexError):
        return None


def parse_public_ip(text: str) -> str | None:
    """Return the text as a normalized IP address, or None when it is not one."""
    candidate = text.strip()[:MAX_PUBLIC_IP_RESPONSE]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


# =============================================================================
# LOOKUPS
# =============================================================================


def fetch_public_ip(
    url: str, timeout: float, get: Callable[..., requests.Response] | None = None
) -> str | None:
    """
    Ask a plain-text IP echo service for the public address. Never raises.

    The body is streamed and at most ``MAX_PUBLIC_IP_RESPONSE`` bytes are read, so a hostile or
    broken service cannot make the provider download something large. ``get`` defaults to
    ``requests.get``, looked up on every call.
    """
    get = get or requests.get
    try:
        response = get(
            url,
            timeout=timeout,
            headers={"User-Agent": PUBLIC_IP_USER_AGENT, "Accept": "text/plain"},
            stream=True,
        )
        try:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_content(chunk_size=MAX_PUBLIC_IP_RESPONSE + 1):
                body.extend(chunk)
                if len(body) > MAX_PUBLIC_IP_RESPONSE:
                    logger.debug("Public IP response is too large")
                    return None
        finally:
            response.close()
        return parse_public_ip(body.decode("utf-8", errors="replace"))
    except requests.RequestException as error:
        logger.debug("Public IP lookup failed: %s", type(error).__name__)
        return None


def lookup_local_ip() -> str | None:
    """Address of the interface that routes to the internet. A UDP connect sends no packet."""
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        try:
            sock.connect(("192.0.2.1", 9))
            return sock.getsockname()[0]
        except OSError:
            return None


def _read(path: Path) -> str | None:
    """Read a small text file, None if it is missing or unreadable."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


# =============================================================================
# PROVIDER
# =============================================================================


class RealMetricsProvider(object):
    """
    Samples the host in a background thread and publishes immutable snapshots.

    Call ``start()`` to run the threads. ``poll_once()`` takes one sample on the calling
    thread, which is what the tests use.
    """

    def __init__(
        self,
        app: AppConfig,
        api: APIConfig,
        *,
        proc_root: Path = Path("/proc"),
        sys_root: Path = Path("/sys"),
        disk_path: str = "/",
        local_ip_lookup: Callable[[], str | None] = lookup_local_ip,
        public_ip_lookup: Callable[[], str | None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the provider. Nothing runs until ``start()``."""
        self._app = app
        self._api = api
        self._proc = proc_root
        self._sys = sys_root
        self._disk_path = disk_path
        self._local_ip_lookup = local_ip_lookup
        self._public_ip_lookup = public_ip_lookup or (
            lambda: fetch_public_ip(api.PUBLIC_IP_URL, api.PUBLIC_IP_TIMEOUT)
        )
        self._clock = clock

        self._lock = threading.Lock()
        self._snapshot = MetricsSnapshot(public_ip=None if api.PUBLIC_IP_ENABLED else "disabled")
        self._previous_cpu: CpuTimes | None = None
        self._next_local_ip = 0.0
        self._public_ip_failing = False

        self._metrics_poller = Poller("metrics", self._metrics_step)
        self._public_ip_poller = Poller("public-ip", self._public_ip_step) if api.PUBLIC_IP_ENABLED else None

    def start(self) -> None:
        """Start the background threads."""
        self._metrics_poller.start()
        if self._public_ip_poller:
            self._public_ip_poller.start()

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the background threads, waiting at most ``timeout`` seconds for each."""
        self._metrics_poller.stop(timeout)
        if self._public_ip_poller:
            self._public_ip_poller.stop(timeout)

    def snapshot(self) -> MetricsSnapshot:
        """Return the latest snapshot."""
        with self._lock:
            return self._snapshot

    def poll_once(self) -> None:
        """Take one sample of every local metric."""
        self._metrics_step()

    def _publish(self, **changes) -> None:
        with self._lock:
            self._snapshot = replace(self._snapshot, **changes)

    def _metrics_step(self) -> float:
        changes: dict[str, float | str | None] = {}

        stat = _read(self._proc / "stat")
        current = parse_cpu_times(stat) if stat else None
        if current is not None:
            if self._previous_cpu is not None:
                fraction = cpu_fraction(self._previous_cpu, current)
                # No jiffies elapsed between two samples: keep the value on screen
                if fraction is not None:
                    changes["cpu"] = fraction
            self._previous_cpu = current
        else:
            changes["cpu"] = None

        meminfo = _read(self._proc / "meminfo")
        changes["mem"] = parse_mem_fraction(meminfo) if meminfo else None

        temp = _read(self._sys / "class" / "thermal" / "thermal_zone0" / "temp")
        changes["temp_c"] = parse_temperature(temp) if temp else None

        uptime = _read(self._proc / "uptime")
        changes["uptime_seconds"] = parse_uptime_seconds(uptime) if uptime else None

        try:
            usage = shutil.disk_usage(self._disk_path)
            visible = usage.used + usage.free
            changes["disk"] = usage.used / visible if visible else None
        except OSError:
            changes["disk"] = None

        now = self._clock()
        if now >= self._next_local_ip:
            self._next_local_ip = now + LOCAL_IP_REFRESH_SECONDS
            changes["local_ip"] = self._local_ip_lookup()

        self._publish(**changes)
        return self._app.DATA_UPDATE_INTERVAL

    def _public_ip_step(self) -> float:
        address = self._public_ip_lookup()
        if address:
            self._public_ip_failing = False
            self._publish(public_ip=address)
            return self._app.HEAVY_GATHER_INTERVAL
        if not self._public_ip_failing:
            logger.warning("Public IP lookup failed, keeping the last value and retrying")
            self._public_ip_failing = True
        return self._api.PUBLIC_IP_RETRY_INTERVAL
