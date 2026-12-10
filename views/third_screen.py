"""
Third screen for displaying Docker containers status.
"""

import math
from collections.abc import Hashable

from PIL import Image, ImageDraw

from providers.models import ContainerInfo, ContainerProvider, ContainerState
from utils.colors import Color
from views.screen import Screen, ScreenContext

GREY: Color = (150, 150, 150, 255)
ORANGE: Color = (255, 150, 50, 255)


class ThirdScreen(Screen):
    """Docker screen. It draws the latest state published by the container provider."""

    STATUS_COLORS: dict[str, Color] = {
        "running": (100, 255, 100, 255),
        "stopped": (255, 100, 100, 255),
        "paused": (255, 200, 100, 255),
        "exited": (255, 150, 100, 255),
        "unknown": (150, 150, 150, 255),
    }

    LINE_HEIGHT = 18
    LIST_TOP = 25

    def __init__(self, context: ScreenContext, containers: ContainerProvider) -> None:
        """Initialize the Docker screen."""
        super().__init__(context)
        self.containers = containers

        self.font = self.get_font_regular()
        self.font_small = self.get_font_small()
        self.icon_font_small = self.get_icon_font_small()

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the Docker screen."""
        state = self.containers.list()
        self.clear_screen(draw)

        self.draw_icon(
            draw,
            "warning" if state.error else "docker",
            (2, 2),
            ORANGE if state.error else (33, 150, 243, 255),
        )
        draw.text((20, 2), "Docker", font=self.font, fill=self.DEFAULT_COLOR)

        if state.error and not state.containers:
            draw.text((90, 4), "No Docker", font=self.font_small, fill=ORANGE)
        else:
            running = sum(1 for c in state.containers if c.status == "running")
            color: Color = (100, 255, 100, 255) if running else GREY
            draw.text((90, 4), f"{running}/{len(state.containers)}", font=self.font_small, fill=color)

        self.draw_horizontal_line(draw, 20)

        if state.error and not state.containers:
            self._draw_error(draw, state)
        elif not state.containers:
            draw.text((20, 50), "No containers", font=self.font, fill=GREY)
        else:
            self._draw_container_list(draw, state)

    def cache_key(self) -> Hashable:
        """The container state and the page on show, the only inputs of ``draw``."""
        state = self.containers.list()
        return (state, self._page(len(state.containers))[0])

    def _draw_error(self, draw: ImageDraw.ImageDraw, state: ContainerState) -> None:
        """Draw the Docker connection error."""
        draw.text((10, 40), "Docker Error", font=self.font, fill=(255, 100, 100, 255))
        message = self.truncate_text(state.error or "Unknown error", 108, self.font_small)
        draw.text((10, 60), message, font=self.font_small, fill=self.DEFAULT_COLOR)
        draw.text((10, 80), "Is Docker running?", font=self.font_small, fill=GREY)

    def _page(self, count: int) -> tuple[int, int, int]:
        """
        The page to show now, the number of pages and the rows per page.

        Pages rotate on the screen clock and are balanced: six containers with room for five
        make two pages of three, not five and one.
        """
        pages = max(1, math.ceil(count / self.config.docker.MAX_VISIBLE_CONTAINERS))
        per_page = max(1, math.ceil(count / pages))
        page = int(self.context.clock() / self.config.docker.PAGE_SECONDS) % pages
        return page, pages, per_page

    def _draw_container_list(self, draw: ImageDraw.ImageDraw, state: ContainerState) -> None:
        """Draw one page of the container list and a footer."""
        page, pages, per_page = self._page(len(state.containers))
        visible = state.containers[page * per_page : (page + 1) * per_page]

        for row, container in enumerate(visible):
            y = self.LIST_TOP + row * self.LINE_HEIGHT
            if y > self.screen_height - 10:
                break
            self._draw_container_row(draw, container, y, dim=state.demo)

        notes = []
        if state.demo:
            notes.append("Demo data")
        if state.error:
            notes.append("Stale")
        if pages > 1:
            notes.append(f"{page + 1}/{pages}")
        if notes:
            draw.text((2, 115), "  ".join(notes), font=self.font_small, fill=GREY)

    def _draw_container_row(
        self, draw: ImageDraw.ImageDraw, container: ContainerInfo, y: int, dim: bool
    ) -> None:
        status = container.status if container.status in ("running", "stopped", "paused") else "unknown"
        status_color = self.STATUS_COLORS.get(container.status, self.STATUS_COLORS["unknown"])
        if dim:
            r, g, b, a = status_color
            status_color = (r // 2 + 64, g // 2 + 64, b // 2 + 64, a)

        self.draw_icon(draw, status, (2, y), status_color, font=self.icon_font_small)
        draw.text(
            (18, y),
            container.name[:12],
            font=self.font_small,
            fill=GREY if dim else self.DEFAULT_COLOR,
        )
        draw.text((85, y), container.uptime, font=self.font_small, fill=(100, 100, 100, 255) if dim else GREY)
