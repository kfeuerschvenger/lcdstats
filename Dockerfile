# Dockerfile
FROM python:3.11-slim-bookworm

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    iputils-ping \
    procps \
    bc \
    libgpiod-dev \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .

# Install Python dependencies (without periphery/spidev for Docker)
RUN pip install --no-cache-dir \
    Pillow==10.3.0 \
    numpy==1.26.4 \
    python-periphery==2.4.1 \
    requests==2.31.0 \
    docker==7.0.0

# Copy application code
COPY . .

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV DISPLAY_MODE=esp32

# Run the application; ESP32_HOST comes from the environment (see docker-compose.yml)
CMD ["sh", "-c", "exec python stats.py --display \"$DISPLAY_MODE\" --esp32-host \"$ESP32_HOST\""]