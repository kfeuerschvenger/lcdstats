"""
Third screen for displaying Docker containers status.
"""
from PIL import Image, ImageDraw
import time
from typing import Dict, List, Optional

from views.screen import Screen, Color
from config.config import docker
from logger import get_logger

logger = get_logger('Docker')


class ThirdScreen(Screen):
    """Third screen class for displaying Docker containers status."""

    # Status colors
    STATUS_COLORS: Dict[str, Color] = {
        "running": (100, 255, 100, 255),   # Green
        "stopped": (255, 100, 100, 255),   # Red
        "paused": (255, 200, 100, 255),    # Orange
        "exited": (255, 150, 100, 255),    # Orange-Red
        "unknown": (150, 150, 150, 255),   # Gray
    }

    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int) -> None:
        """Initializes the docker containers screen."""
        super().__init__(is_raspberry, screen_width, screen_height)

        # Load fonts using parent class helpers
        self.font = self.get_font_regular()
        self.font_small = self.get_font_small()
        self.icon_font = self.get_icon_font()
        self.icon_font_small = self.get_icon_font_small()

        self.last_update = 0.0
        self.containers: List[Dict] = []
        self.scroll_offset = 0
        self.docker_error: Optional[str] = None
        self.docker_client = None

        # Try to initialize Docker client
        self._init_docker_client()

    def _init_docker_client(self) -> None:
        """Initialize Docker client connection."""
        try:
            import docker
            self.docker_client = docker.from_env()
            # Test connection
            self.docker_client.ping()
            self.docker_error = None
            logger.info("Docker client initialized successfully")
        except ImportError:
            self.docker_error = "Docker SDK not installed"
            logger.warning(self.docker_error)
        except Exception as e:
            self.docker_error = f"Conn error: {str(e)[:30]}"
            logger.error(f"Docker connection failed: {e}")

    def _format_uptime(self, started_at: str) -> str:
        """Convert Docker timestamp to human-readable uptime."""
        if not started_at:
            return "-"

        try:
            from datetime import datetime, timezone
            # Parse Docker timestamp (e.g., "2024-01-01T12:00:00.123456789Z")
            # Remove microseconds for simpler parsing
            if '.' in started_at:
                started_at = started_at.split('.')[0] + 'Z'

            start_time = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
            now = datetime.now(timezone.utc)

            if start_time.tzinfo is None:
                start_time = start_time.replace(tzinfo=timezone.utc)

            delta = now - start_time

            # Format delta
            days = delta.days
            hours, remainder = divmod(delta.seconds, 3600)
            minutes, _ = divmod(remainder, 60)

            if days > 0:
                return f"{days}d {hours}h"
            elif hours > 0:
                return f"{hours}h {minutes}m"
            else:
                return f"{minutes}m"
        except Exception as e:
            logger.warning(f"Failed to format uptime: {e}")
            return "-"

    def _fetch_real_containers(self) -> List[Dict]:
        """Fetch real Docker containers."""
        if not self.docker_client:
            return []

        try:
            containers = []
            # Get all containers (including stopped ones)
            docker_containers = self.docker_client.containers.list(all=True)

            for container in docker_containers:
                # Get container attributes
                attrs = container.attrs
                state = attrs.get('State', {}).get('Status', 'unknown').lower()

                # Map Docker states to our statuses
                if state == 'running':
                    status = 'running'
                elif state == 'exited':
                    status = 'stopped'
                elif state == 'paused':
                    status = 'paused'
                else:
                    status = 'unknown'

                # Get container name (remove leading slash)
                name = container.name

                # Get uptime for running containers
                if status == 'running':
                    started_at = attrs.get('State', {}).get('StartedAt', '')
                    uptime = self._format_uptime(started_at)
                else:
                    uptime = '-'

                containers.append({
                    'name': name,
                    'status': status,
                    'uptime': uptime,
                    'real': True
                })

            logger.debug(f"Fetched {len(containers)} containers from Docker")
            return containers

        except Exception as e:
            self.docker_error = f"Fetch error: {str(e)[:20]}"
            logger.error(f"Failed to fetch containers: {e}")
            return []

    def _generate_demo_containers(self) -> List[Dict]:
        """Generate demo container data for development."""
        # Demo containers with rotating states
        base_containers = [
            {"name": "postgres", "status": "running", "uptime": "2d 5h", "real": False},
            {"name": "redis", "status": "running", "uptime": "1d 12h", "real": False},
            {"name": "nginx", "status": "running", "uptime": "5h 23m", "real": False},
            {"name": "api-backend", "status": "stopped", "uptime": "-", "real": False},
            {"name": "worker-1", "status": "running", "uptime": "3h 45m", "real": False},
            {"name": "mongodb", "status": "paused", "uptime": "8h 12m", "real": False},
        ]

        # Simulate some state changes over time
        cycle = int(time.time() / 10) % 3
        if cycle == 1:
            base_containers[3]["status"] = "running"
            base_containers[3]["uptime"] = "2m"
        elif cycle == 2:
            base_containers[5]["status"] = "running"

        return base_containers

    def update(self, delta: float) -> None:
        """Updates the container data if the interval has passed."""
        self.last_update += delta

        if self.last_update >= docker.CONTAINER_UPDATE_INTERVAL:
            self.last_update = 0.0

            # Try to fetch real containers if Docker is available
            if self.docker_client and not self.docker_error:
                real_containers = self._fetch_real_containers()
                if real_containers:
                    self.containers = real_containers
                else:
                    if not self.is_raspberry:
                        logger.debug("No real containers found, using demo data")
                        self.containers = self._generate_demo_containers()
                    else:
                        self.containers = []
            else:
                if not self.is_raspberry:
                    logger.debug("Docker unavailable, using demo data")
                    self.containers = self._generate_demo_containers()
                else:
                    self.containers = []

        # Scroll if there are many containers
        if len(self.containers) > docker.MAX_VISIBLE_CONTAINERS:
            total_height = len(self.containers) * 18
            self.scroll_offset = (self.scroll_offset + delta * docker.SCROLL_SPEED) % total_height

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draws the docker containers screen."""
        self.clear_screen(draw)

        # Header with Docker status
        docker_icon_color: Color = (33, 150, 243, 255)  # Docker blue

        if self.docker_error:
            docker_icon_color = (255, 150, 50, 255)  # Orange for warning
            self.draw_icon(draw, "warning", (2, 2), docker_icon_color)
        else:
            self.draw_icon(draw, "docker", (2, 2), docker_icon_color)

        header_text = "Docker"
        if self.docker_error and not self.is_raspberry:
            header_text = "Docker (Demo)"

        draw.text((20, 2), header_text, font=self.font, fill=self.DEFAULT_COLOR)

        # Container count or error message
        if self.docker_error and not self.containers:
            # Show error in count area
            error_text = "No Docker"
            error_color: Color = (255, 150, 50, 255)
            draw.text((90, 4), error_text, font=self.font_small, fill=error_color)
        else:
            running_count = sum(1 for c in self.containers if c["status"] == "running")
            total_count = len(self.containers)
            count_text = f"{running_count}/{total_count}"
            count_color: Color = (100, 255, 100, 255) if running_count > 0 else (150, 150, 150, 255)
            draw.text((90, 4), count_text, font=self.font_small, fill=count_color)

        # Separator line
        self.draw_horizontal_line(draw, 20)

        # Show appropriate content based on state
        if self.docker_error and not self.containers:
            self._draw_error(draw)
        elif not self.containers:
            self._draw_no_containers(draw)
        else:
            self._draw_container_list(draw)

    def _draw_error(self, draw: ImageDraw.ImageDraw) -> None:
        """Draw Docker connection error."""
        error_y = 40
        error_color: Color = (255, 100, 100, 255)
        draw.text((10, error_y), "Docker Error", font=self.font, fill=error_color)

        # Truncate error message
        error_msg = self.docker_error or "Unknown error"
        if len(error_msg) > 20:
            error_msg = error_msg[:17] + "..."

        draw.text((10, error_y + 20), error_msg, font=self.font_small, fill=self.DEFAULT_COLOR)

        # Hint for Windows
        if not self.is_raspberry:
            hint_color: Color = (150, 150, 150, 255)
            draw.text((10, error_y + 40), "Start Docker Desktop", font=self.font_small, fill=hint_color)

    def _draw_no_containers(self, draw: ImageDraw.ImageDraw) -> None:
        """Draw message when no containers are found."""
        msg_y = 50
        msg_color: Color = (150, 150, 150, 255)
        draw.text((20, msg_y), "No containers", font=self.font, fill=msg_color)

    def _draw_container_list(self, draw: ImageDraw.ImageDraw) -> None:
        """Draw the list of containers."""
        y_start = 25
        line_height = 18

        showing_demo = any(not c.get('real', True) for c in self.containers)

        for i, container in enumerate(self.containers[:docker.MAX_VISIBLE_CONTAINERS]):
            y_pos = y_start + (i * line_height)

            if y_pos > self.screen_height - 10:
                break

            # Status icon
            status = container["status"]
            status_color: Color = self.STATUS_COLORS.get(status, self.STATUS_COLORS["unknown"])

            if status == "running":
                icon_name = "running"
            elif status == "stopped":
                icon_name = "stopped"
            elif status == "paused":
                icon_name = "paused"
            else:
                icon_name = "unknown"

            # Dim demo containers slightly
            if not container.get('real', True):
                r, g, b, a = status_color
                status_color = (r // 2 + 64, g // 2 + 64, b // 2 + 64, a)

            self.draw_icon(draw, icon_name, (2, y_pos), status_color, font=self.icon_font_small)

            # Container name (truncated if too long)
            name = container["name"][:12]
            name_color: Color = self.DEFAULT_COLOR
            if not container.get('real', True):
                name_color = (150, 150, 150, 255)

            draw.text((18, y_pos), name, font=self.font_small, fill=name_color)

            # Uptime
            uptime = container["uptime"]
            uptime_color: Color = (150, 150, 150, 255)
            if not container.get('real', True):
                uptime_color = (100, 100, 100, 255)

            draw.text((85, y_pos), uptime, font=self.font_small, fill=uptime_color)

        # Footer with info about demo data or scroll indicator
        footer_color: Color = (150, 150, 150, 255)
        if showing_demo and not self.is_raspberry:
            draw.text((2, 115), "Demo data - Start Docker",
                     font=self.font_small, fill=footer_color)
        elif len(self.containers) > docker.MAX_VISIBLE_CONTAINERS:
            draw.text((2, 115), f"+{len(self.containers) - docker.MAX_VISIBLE_CONTAINERS} more",
                     font=self.font_small, fill=footer_color)
