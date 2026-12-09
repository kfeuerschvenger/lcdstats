# syntax=docker/dockerfile:1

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

COPY --chown=lcdstats:lcdstats . .

USER lcdstats

ENV PYTHONUNBUFFERED=1
ENV DISPLAY_MODE=esp32

# The application is PID 1 (exec below), so its command line proves it is alive.
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import pathlib, sys; sys.exit(0 if b'stats.py' in pathlib.Path('/proc/1/cmdline').read_bytes() else 1)"]

# ESP32_HOST comes from the environment (see docker-compose.yml)
CMD ["sh", "-c", "exec python stats.py --display \"$DISPLAY_MODE\" --esp32-host \"$ESP32_HOST\""]
