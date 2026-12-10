"""
Manual demos for the ILI9163 panel. They need the real hardware, so pytest does not run them.

Usage, from the repository root on the Raspberry Pi:

    python -m tools.hardware_demo            # interactive menu
    python -m tools.hardware_demo all        # run every demo
    python -m tools.hardware_demo colors     # run one demo
"""

import sys
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw

from config.config import PROJECT_ROOT, load_config
from utils.rgb565 import rgb888_to_rgb565

if TYPE_CHECKING:
    from devices.ILI9163 import ILI9163

TEST_IMAGE = PROJECT_ROOT / "tests" / "resources" / "test.bmp"
SIZE = (128, 128)

COLORS = [
    ("Red", (255, 0, 0)),
    ("Green", (0, 255, 0)),
    ("Blue", (0, 0, 255)),
    ("Yellow", (255, 255, 0)),
    ("Cyan", (0, 255, 255)),
    ("Magenta", (255, 0, 255)),
    ("White", (255, 255, 255)),
    ("Black", (0, 0, 0)),
]


def open_display() -> "ILI9163":
    """Create the display from the same configuration the application uses."""
    from devices.ILI9163 import ILI9163

    hardware = load_config().hardware
    return ILI9163(
        spi_bus=hardware.SPI_BUS,
        spi_device=hardware.SPI_DEVICE,
        dc_pin=hardware.DC_PIN,
        rst_pin=hardware.RST_PIN,
        cs_pin=hardware.CS_PIN,
        width=hardware.SCREEN_WIDTH,
        height=hardware.SCREEN_HEIGHT,
        rotation=hardware.SCREEN_ROTATE,
        gpio_chip=hardware.GPIO_CHIP,
        column_offset=hardware.COLUMN_OFFSET,
        row_offset=hardware.ROW_OFFSET,
    )


def grid_test(display: "ILI9163") -> None:
    """White line on the left edge, grey square top left, red line across the middle."""
    image = Image.new("RGB", SIZE, (0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1, 127), fill=(255, 255, 255))
    draw.rectangle((0, 0, 20, 20), fill=(127, 127, 127))
    draw.rectangle((0, 63, 127, 64), fill=(255, 0, 0))
    display.display(image)
    time.sleep(5)


def image_test(display: "ILI9163") -> None:
    """Show the bundled test bitmap."""
    if not TEST_IMAGE.exists():
        raise FileNotFoundError(f"Image not found: {TEST_IMAGE}")
    display.display(Image.open(TEST_IMAGE).resize(SIZE))
    time.sleep(5)


def colors_test(display: "ILI9163") -> None:
    """Fill the panel with each primary and secondary colour."""
    for name, (r, g, b) in COLORS:
        print(f"Showing {name}")
        display.clear(rgb888_to_rgb565(r, g, b))
        time.sleep(1)


TESTS = {"grid": grid_test, "image": image_test, "colors": colors_test}


def run_all(display: "ILI9163") -> None:
    """Run every demo in order."""
    for name, test in TESTS.items():
        print(f"\n--- Running {name} test ---")
        test(display)


def show_menu(display: "ILI9163") -> None:
    """Ask which demo to run."""
    print("\nSelect a test to run:")
    for index, name in enumerate(TESTS, 1):
        print(f"{index}. {name}")
    print(f"{len(TESTS) + 1}. all (run all tests)")
    choice = input("Enter the number of the test: ").strip()

    try:
        index = int(choice)
    except ValueError:
        print("Invalid input. Please enter a number.")
        return
    if 1 <= index <= len(TESTS):
        TESTS[list(TESTS)[index - 1]](display)
    elif index == len(TESTS) + 1:
        run_all(display)
    else:
        print("Invalid selection.")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 1 and args[0] != "all" and args[0] not in TESTS:
        print(f"Unknown test '{args[0]}'. Available tests: {', '.join(TESTS)} or 'all'")
        return 2

    display = open_display()
    try:
        if len(args) == 1:
            run_all(display) if args[0] == "all" else TESTS[args[0]](display)
        else:
            show_menu(display)
    finally:
        display.clear()
        display.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
