# syntax=docker/dockerfile:1

# Needs BuildKit (the default builder in Docker 23 and newer): the runtime stage uses RUN --mount.
# Build stage: compile the wheels that have no prebuilt aarch64 wheel (spidev).
FROM python:3.11-slim-bookworm AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# Runtime stage: no compiler, no root.
FROM python:3.11-slim-bookworm

RUN useradd --system --create-home --uid 10001 lcdstats

WORKDIR /app

COPY requirements.txt .
RUN --mount=type=bind,from=builder,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --find-links /wheels -r requirements.txt

# Only what the application imports, so nothing else in the build context reaches the image.
COPY --chown=lcdstats:lcdstats stats.py bootstrap.py input_handler.py logger.py rendering.py resource_manager.py screen_manager.py weather_data.py ./
COPY --chown=lcdstats:lcdstats config/ ./config/
COPY --chown=lcdstats:lcdstats devices/ ./devices/
COPY --chown=lcdstats:lcdstats providers/ ./providers/
COPY --chown=lcdstats:lcdstats utils/ ./utils/
COPY --chown=lcdstats:lcdstats views/ ./views/
COPY --chown=lcdstats:lcdstats fonts/ ./fonts/
COPY --chown=lcdstats:lcdstats tools/ ./tools/

USER lcdstats

ENV PYTHONUNBUFFERED=1
ENV DISPLAY_MODE=esp32

# The main loop touches this file about once a second. A hung loop stops touching it, which a
# check on the process alone would not notice. A missing file fails the check too.
ENV LCDSTATS_HEARTBEAT_FILE=/tmp/lcdstats.heartbeat
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, sys, time; sys.exit(0 if time.time() - os.stat(os.environ['LCDSTATS_HEARTBEAT_FILE']).st_mtime < 30 else 1)"]

# ESP32_HOST comes from the environment (see docker-compose.yml)
CMD ["sh", "-c", "exec python stats.py --display \"$DISPLAY_MODE\" --esp32-host \"$ESP32_HOST\""]
