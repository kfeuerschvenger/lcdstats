# Showcase capture

Retakes the screenshots and the hero animation used in the documentation. It renders the real screens headless, with simulated data and a fixed clock, so two runs produce the same pixels.

```mermaid
flowchart LR
  R[rig: demo providers, fixed clock, four screens] --> G{assert_demo}
  G -->|real data| F[FAIL, exit 1]
  G -->|simulated only| S[stills: compose_frame, x4 nearest]
  G -->|simulated only| H[hero: ScreenManager and a simulated button, 30 FPS]
  S --> RAW[slug.png 512x512]
  S --> FR[slug-framed.png in the LCD module]
  H --> PNG[frame sequence in a temp dir]
  PNG --> GIF[hero.gif, two-pass palette]
  PNG --> MP4[hero.mp4, H.264 yuv420p]
```

## Run it

From the repository root, with the project virtual environment:

```bash
# Windows (Git Bash)
FFMPEG=/path/to/ffmpeg .venv/Scripts/python -m tools.showcase.capture
SLUGS=system,duck .venv/Scripts/python -m tools.showcase.capture
.venv/Scripts/python -m tools.showcase.capture --out some/dir

# Linux and macOS
FFMPEG=/path/to/ffmpeg .venv/bin/python -m tools.showcase.capture
SLUGS=system,duck .venv/bin/python -m tools.showcase.capture
.venv/bin/python -m tools.showcase.capture --out some/dir
```

Outputs go to `docs/assets/screens/` unless `--out` says otherwise. Each shot prints `OK` or `FAIL` and the exit code is non-zero if any failed.

| Slug | Files |
|---|---|
| `system` | `system.png`, `system-framed.png` |
| `weather` | `weather.png`, `weather-framed.png` |
| `docker` | `docker.png`, `docker-framed.png` |
| `duck` | `duck.png`, `duck-framed.png`, the dance frame set by `DUCK_STILL_FRAME` in `stills.py` |
| `hero` | `hero.gif`, `hero.mp4` |

`SLUGS` is a comma separated list. Unset, every shot is taken. The stills need only Pillow. The `hero` shot needs ffmpeg: set `FFMPEG` to the binary, or leave it on the `PATH`. Without it only the `hero` shot fails.

## What it asserts

Before any shot is rendered the rig checks, and exits non-zero with `FAIL` if any check does not hold:

- The demo flag is on. The configuration is built from a literal mapping, so no environment variable or `.env` file can reach it.
- The metrics, weather and container providers are the `Demo*` classes, and the screens read exactly those instances.
- The local and public addresses the system screen shows are inside the RFC 5737 documentation ranges.

Nothing touches the network, Docker or the hardware. The wall clock is fixed at 09:41 and the monotonic clock only moves when the capture advances it. The "14:32" on the weather screen is not a time of day: it is the weather refresh countdown, the 900 second interval minus the 28 second start clock.

## The hero

The hero is a real `ScreenManager` driven by the same `InputHandler` state machine as the hardware, fed by a simulated button on a clock that advances one 30 FPS frame at a time. The script is built by `make_script` in `hero.py`: system, a press to weather, a press to docker (both pages), a press to the duck for two dance loops, then a long press whose progress ring fills and is released before it completes. A release before the long press threshold counts as a short press, so the display wraps back to the system screen and the loop has no jump.

Demo metrics are read at whole seconds, the pace of the real metrics poller, so the figures tick once a second instead of flickering on every frame.

The GIF uses a palette built from the whole clip (`palettegen`, then `paletteuse`) and no scaling filter, so pixels stay square. It must stay under 8 MB or the shot fails. The MP4 is H.264 in `yuv420p` at 30 fps.

Measure smoothness with:

```bash
ffmpeg -i docs/assets/screens/hero.mp4 -vf mpdecimate,showinfo -f null -
```

Each `showinfo` line is a distinct frame. The screens are still between presses, so distinct frames cluster where something moves: the duck (about 6 FPS, the pace of its source animation) and the progress ring.

## After a feature

1. Change what a screen shows, or the demo data in `providers/demo.py` if the new feature needs a value.
2. Run the capture and read the framed stills and a few hero frames.
3. Commit the changed files under `docs/assets/screens/`.

A new screen needs an entry in `SCREEN_SLUGS` (`stills.py`) and, if it belongs in the hero, a step in `make_script`.
