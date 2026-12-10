"""Docker container provider, running in a background thread."""

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from config.config import DockerConfig
from logger import get_logger
from providers.models import ContainerInfo, ContainerState
from providers.poller import Poller
from utils.formatting import format_container_uptime

if TYPE_CHECKING:
    from docker import DockerClient

logger = get_logger("Docker")

RETRY_SECONDS = 15.0
SDK_MISSING_RETRY_SECONDS = 3600.0
STARTED_AT_TTL_SECONDS = 60.0
DOCKER_TIMEOUT_SECONDS = 5

STATUS_MAP = {
    "running": "running",
    "exited": "stopped",
    "dead": "stopped",
    "created": "stopped",
    "paused": "paused",
}


def map_status(state: str) -> str:
    """Map a Docker state to running, stopped, paused or unknown."""
    return STATUS_MAP.get(state.lower(), "unknown")


def parse_started_at(started_at: str) -> datetime | None:
    """Parse a Docker timestamp such as ``2024-01-01T12:00:00.123456789Z``."""
    if not started_at or started_at.startswith("0001-01-01"):
        return None
    text = started_at.split(".")[0].removesuffix("Z")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def connect_docker() -> "DockerClient":
    """Create a Docker client and check the daemon answers. Raises on failure."""
    import docker

    # Without a timeout a daemon that accepts and never answers would stall the poller forever
    client = docker.from_env(timeout=DOCKER_TIMEOUT_SECONDS)
    client.ping()
    return client


class RealContainerProvider(object):
    """
    Lists containers in the background and reconnects after a failure.

    The last good list is kept while the daemon is unreachable and the error clears as soon
    as a request succeeds again.
    """

    def __init__(
        self,
        config: DockerConfig,
        *,
        client_factory: Callable[[], Any] = connect_docker,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Create the provider. Nothing runs until ``start()``."""
        self._config = config
        self._client_factory = client_factory
        self._clock = clock
        self._now = now
        self._client: DockerClient | None = None
        self._started_at_cache: dict[str, tuple[str, float, tuple[str, str]]] = {}
        self._lock = threading.Lock()
        self._state = ContainerState()
        self._poller = Poller("docker", self.refresh)

    def start(self) -> None:
        """Start the background thread."""
        self._poller.start()

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the thread, waiting at most ``timeout`` seconds, and release the client."""
        self._poller.stop(timeout)
        self._drop_client()

    def list(self) -> ContainerState:
        """Return the latest state."""
        with self._lock:
            return self._state

    def refresh(self) -> float:
        """Poll once and publish the result. Returns the delay before the next poll."""
        previous = self.list().containers

        if self._client is None:
            retry_in = self._connect(previous)
            if retry_in is not None:
                return retry_in

        try:
            containers = self._read_containers()
        except Exception as error:
            self._log_failure("Docker request failed", error)
            self._drop_client()
            self._publish(ContainerState(containers=previous, error="Request failed"))
            return RETRY_SECONDS

        self._publish(ContainerState(containers=containers))
        return self._config.CONTAINER_UPDATE_INTERVAL

    def _connect(self, previous: tuple[ContainerInfo, ...]) -> float | None:
        """Create the client. Returns the delay before the next poll when that failed, else None."""
        try:
            self._client = self._client_factory()
            logger.info("Docker client connected")
        except ImportError:
            self._publish(ContainerState(error="Docker SDK not installed"))
            return SDK_MISSING_RETRY_SECONDS
        except Exception as error:
            self._log_failure("Docker connection failed", error)
            self._publish(ContainerState(containers=previous, error="No connection"))
            return RETRY_SECONDS
        return None

    @staticmethod
    def _log_failure(message: str, error: Exception) -> None:
        """Log the error type, the detail at debug level, and a hint when the socket is not readable."""
        logger.warning("%s: %s", message, type(error).__name__)
        logger.debug(str(error))
        if "permission denied" in str(error).lower():
            logger.warning("Docker socket permission denied, check that DOCKER_GID matches the docker group")

    def _read_containers(self) -> tuple[ContainerInfo, ...]:
        """One list request, plus an inspect for each running container whose start time is not cached."""
        raw_containers = self._client.api.containers(all=True)
        now = self._clock()
        live_ids = set()
        result = []
        for raw in raw_containers:
            container_id = raw.get("Id", "")
            live_ids.add(container_id)
            status = map_status(str(raw.get("State", "unknown")))
            names = raw.get("Names") or [container_id[:12]]
            name = str(names[0]).lstrip("/")
            uptime = "-"
            if status == "running":
                # A restart changes the status text ("Up 3 hours" becomes "Up 2 seconds"), which
                # invalidates the cached start time even inside the TTL
                marker = (str(raw.get("State", "")), str(raw.get("Status", "")))
                started = self._started_at(container_id, now, marker)
                parsed = parse_started_at(started)
                if parsed is not None:
                    uptime = format_container_uptime(self._now() - parsed)
            result.append(ContainerInfo(name=name, status=status, uptime=uptime))
        for stale in set(self._started_at_cache) - live_ids:
            del self._started_at_cache[stale]
        logger.debug("Fetched %s containers", len(result))
        return tuple(result)

    def _started_at(self, container_id: str, now: float, marker: tuple[str, str]) -> str:
        cached = self._started_at_cache.get(container_id)
        if cached and cached[2] == marker and now - cached[1] < STARTED_AT_TTL_SECONDS:
            return cached[0]
        inspected = self._client.api.inspect_container(container_id)
        started = str(inspected.get("State", {}).get("StartedAt", ""))
        self._started_at_cache[container_id] = (started, now, marker)
        return started

    def _drop_client(self) -> None:
        client, self._client = self._client, None
        self._started_at_cache.clear()
        if client is not None:
            try:
                client.close()
            except Exception:
                logger.debug("Error closing the Docker client", exc_info=True)

    def _publish(self, state: ContainerState) -> None:
        with self._lock:
            self._state = state
