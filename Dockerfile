# syntax=docker/dockerfile:1

# Needs BuildKit (the default builder in Docker 23 and newer): the runtime stage uses RUN --mount.
# Build stage: compile the wheels that have no prebuilt aarch64 wheel (spidev).
FROM python:3.11-slim-bookworm AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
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
# The files stay owned by root: the application only reads them, so the unprivileged user cannot modify them.
COPY stats.py bootstrap.py input_handler.py logger.py rendering.py resource_manager.py screen_manager.py weather_data.py ./
COPY config/ ./config/
COPY devices/ ./devices/
COPY providers/ ./providers/
COPY utils/ ./utils/
COPY views/ ./views/
COPY fonts/ ./fonts/
COPY resources/ ./resources/
COPY tools/ ./tools/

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
