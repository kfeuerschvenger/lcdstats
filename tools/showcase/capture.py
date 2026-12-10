"""
Retake the documentation screenshots and the hero animation.

    python -m tools.showcase.capture                  # every shot
    SLUGS=system,duck python -m tools.showcase.capture
    python -m tools.showcase.capture --out some/dir

Every shot prints ``OK`` or ``FAIL`` and the exit code is non-zero if any failed. The rig
asserts that only simulated data is on screen before anything is rendered.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from config.config import PROJECT_ROOT
from logger import get_logger
from tools.showcase.bezel import LcdFrame
from tools.showcase.hero import capture_hero, find_ffmpeg
from tools.showcase.rig import Rig, ShowcaseError, assert_demo, build_rig
from tools.showcase.stills import SCREEN_SLUGS, capture_still

logger = get_logger("ShowcaseCapture")

HERO_SLUG = "hero"
ALL_SLUGS = (*SCREEN_SLUGS, HERO_SLUG)
DEFAULT_OUT = PROJECT_ROOT / "docs" / "assets" / "screens"


def select_slugs(wanted: str | None) -> list[str]:
    """The shots to take: every one, or the comma separated slugs in ``wanted``."""
    if not wanted or not wanted.strip():
        return list(ALL_SLUGS)
    slugs = [slug.strip() for slug in wanted.split(",") if slug.strip()]
    unknown = [slug for slug in slugs if slug not in ALL_SLUGS]
    if unknown:
        raise ShowcaseError(f"unknown slug {', '.join(unknown)}, expected one of {', '.join(ALL_SLUGS)}")
    return slugs


def capture_stills(out_dir: Path, slugs: Sequence[str], rig: Rig | None = None) -> list[Path]:
    """Take the still shots named in ``slugs`` and return every file written."""
    rig = rig or build_rig()
    assert_demo(rig.config, rig.providers, rig.screens)
    frame = LcdFrame()
    written: list[Path] = []
    for slug in slugs:
        written += capture_still(rig, slug, out_dir, frame)
    return written


def take_shot(slug: str, out_dir: Path) -> list[Path]:
    """Take one shot on a freshly built, freshly checked rig."""
    rig = build_rig()
    if slug == HERO_SLUG:
        return capture_hero(rig, out_dir, find_ffmpeg())
    return capture_stills(out_dir, [slug], rig)


def run(out_dir: Path, slugs: Sequence[str]) -> int:
    """Take every shot, print its result and return the process exit code."""
    failures = 0
    for slug in slugs:
        try:
            files = take_shot(slug, out_dir)
        except Exception as error:
            # Any failure in one shot, expected or not, must not stop the remaining shots: it is
            # reported as FAIL and turns the exit code non-zero
            logger.debug("shot %s failed", slug, exc_info=True)
            failures += 1
            print(f"FAIL {slug}: {type(error).__name__}: {error}")
        else:
            print(f"OK   {slug}: {', '.join(path.name for path in files)}")
    return 1 if failures else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(
        prog="python -m tools.showcase.capture",
        description="Retake the documentation screenshots and the hero animation.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory")
    args = parser.parse_args(argv)
    try:
        slugs = select_slugs(os.environ.get("SLUGS"))
    except ShowcaseError as error:
        print(f"FAIL {error}")
        return 1
    return run(args.out, slugs)


if __name__ == "__main__":
    sys.exit(main())
