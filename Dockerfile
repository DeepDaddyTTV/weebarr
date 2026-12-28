# Weebarr Docker Image

FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements-prod.txt .
RUN pip install --no-cache-dir -r requirements-prod.txt

# Copy application code
COPY src/ /app/src/
COPY config/default.yaml /app/config/
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# Create config directory
RUN mkdir -p /config

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    WEEBARR_HOST=0.0.0.0 \
    WEEBARR_PORT=8888 \
    PUID=1000 \
    PGID=1000

# Volume reserved for future persistent configuration and data
VOLUME ["/config"]

# Expose web port
EXPOSE 8888

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8888/api/health || exit 1

# Hand /config to PUID:PGID, then run without root privileges
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["python", "-m", "src.main"]
