# SpeakBloom: one container. FastAPI serves the API and the built frontend on one origin,
# so the browser never talks to a provider and production needs no CORS.
#
#   docker build -t speakbloom .
#   docker run --rm -p 8000:8000 --env-file .env speakbloom
#
# Secrets come from the environment at run time; none are baked into the image.
#
# Base images are build arguments so a mirror can be used when Docker Hub rate-limits, e.g.
#   --build-arg NODE_IMAGE=public.ecr.aws/docker/library/node:22-slim
#   --build-arg PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.12-slim

ARG NODE_IMAGE=node:22-slim
ARG PYTHON_IMAGE=python:3.12-slim

# --- Frontend build -----------------------------------------------------------------------
FROM ${NODE_IMAGE} AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Runtime ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# ffprobe (from ffmpeg) measures recording length; without it uploads skip the duration check.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./app
COPY demo ../demo
COPY --from=frontend /app/frontend/dist ../frontend/dist

RUN useradd --create-home --uid 10001 speakbloom
USER speakbloom

ENV PATH="/app/backend/.venv/bin:$PATH" \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=4)"

# PORT lets hosts that assign a port (Render, Railway, Cloud Run, Fly) set it.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\""]
