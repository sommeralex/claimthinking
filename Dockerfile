FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLAIMTHINKING_DOCKER=1 \
    CLAIMTHINKING_ALLOW_NETWORK=1 \
    OLLAMA_BASE_URL=http://host.docker.internal:11434

WORKDIR /app

# Install core optional scientific/PDF dependencies cleanly across linux/amd64 and linux/arm64
RUN pip install --no-cache-dir pypdf pypdfium2 PyYAML requests

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
# No examples/: the image must never carry documents from the build machine's working copy
# (uploads into the example folder are not committed and may be private). Mount a vault instead.

RUN pip install --no-cache-dir --no-deps -e .

VOLUME ["/vault"]
EXPOSE 8765

# Listens on all container interfaces so port forwarding works; publish the port on the host's
# loopback only (docker run -p 127.0.0.1:8765:8765, as docker-compose.yml does). No sign-in yet.
CMD ["python3", "-m", "claimthinking", "--vault", "/vault", "serve", "--host", "0.0.0.0", "--port", "8765"]
