ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.12-python3.13-trixie-slim
# Keep the Python minor version and Debian release identical in both images:
# the venv built in the builder is copied into the runtime image and its
# python symlinks must resolve to the same interpreter on every platform.
ARG PYTHON_IMAGE=python:3.13-slim-trixie

# Builder: uv image resolves and installs dependencies into a virtualenv.
FROM --platform=$TARGETPLATFORM ${UV_IMAGE} AS builder
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Install dependencies first for better layer caching.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

# Copy the application and install the project.
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# Runtime: plain Python image without uv.
FROM --platform=$TARGETPLATFORM ${PYTHON_IMAGE}
ENV PORT=8000 \
    PATH="/app/.venv/bin:$PATH"
RUN apt-get update \
    && apt-get install -y --no-install-recommends wget \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app /app
WORKDIR /app
HEALTHCHECK --interval=10s --retries=60 CMD wget --spider -q "http://localhost:${PORT:-8000}"
CMD ["sh", "-c", "fastapi run --host 0.0.0.0 --port ${PORT:-8000}"]
