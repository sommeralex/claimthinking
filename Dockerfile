FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLAIMTHINKING_DOCKER=1 \
    OLLAMA_BASE_URL=http://host.docker.internal:11434

WORKDIR /app

# Install core optional scientific/PDF dependencies cleanly across linux/amd64 and linux/arm64
RUN pip install --no-cache-dir pypdf PyYAML requests

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY examples/ ./examples/

RUN pip install --no-cache-dir --no-deps -e .

VOLUME ["/vault"]
EXPOSE 8765

# Default runs the cross-platform Visualization Studio bound for container port forwarding
CMD ["python3", "-m", "claimthinking", "--vault", "/app/examples/exoplanet_vault", "serve", "--host", "0.0.0.0", "--port", "8765"]
