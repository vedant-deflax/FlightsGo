# syntax=docker/dockerfile:1

# --------------------------------------------------------------------------
# Flight Reservation Backend - Dockerfile
#
# Single-stage build using the official slim Python image. Dependencies
# are installed in a separate layer from the application code so that
# `docker build` can reuse the cached dependency layer whenever only
# source code changes (i.e. requirements.txt is unchanged) - this keeps
# rebuilds fast during development.
# --------------------------------------------------------------------------

FROM python:3.12-slim

# Prevents Python from writing .pyc files and buffers stdout - both
# desirable in containers (no stray bytecode files, logs stream immediately
# instead of being buffered until the process exits).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# NOTE: no build toolchain (gcc, libpq-dev, etc.) is installed here. All
# native-extension dependencies used by this project (psycopg2-binary,
# cryptography, bcrypt) ship prebuilt manylinux wheels for this image's
# platform, so pip installs them without compiling anything. This keeps
# the image smaller and the build faster. If a future dependency doesn't
# ship a wheel for your target platform, add build deps back here.

# Install Python dependencies first, separately from app code, so this
# (slow) layer is cached across builds unless requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Now copy the application source.
COPY app ./app
COPY scripts ./scripts

# Run as a non-root user - a basic container security best practice.
RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Simple container-level health check hitting the app's own /health route.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# No --reload here: reload is a dev-only feature (file-watching overhead,
# not meant for production). docker-compose overrides this command for
# local development with --reload instead of duplicating the Dockerfile.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
