# syntax=docker/dockerfile:1
# DrillX: one image for the app (default target "app") and a separate test stage.
# Images contain the supplied S5 field acquisition in source/. Keep them local;
# do not push them to a public registry.

# Same minor version as the project's development environment (.venv: Python 3.14).
# The official image is multi-architecture: Apple Silicon (arm64) and x86 (amd64)
# both pull a native build. No platform is forced.
ARG PYTHON_IMAGE=python:3.14-slim-trixie

# ---------------------------------------------------------------- base
FROM ${PYTHON_IMAGE} AS base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# Unprivileged account. Fixed IDs make volume ownership predictable.
RUN groupadd --system --gid 10001 drillx \
    && useradd --system --uid 10001 --gid drillx --home-dir /app --shell /usr/sbin/nologin drillx
# The application uses only the Python standard library: nothing to install.
# Files are owned by root and world-readable (a+rX) whatever their mode on the
# host, so the unprivileged user can read but not modify them.
COPY --chown=root:root --chmod=a+rX,go-w server.py ./
COPY --chown=root:root --chmod=a+rX,go-w drillx/ ./drillx/
COPY --chown=root:root --chmod=a+rX,go-w static/ ./static/
COPY --chown=root:root --chmod=a+rX,go-w source/ ./source/
# Writable data folder for datasets/ and test-runs/. The named volume mounted
# here is initialised from this directory, so it is owned by drillx as well.
RUN mkdir -p /app/.drillx/datasets /app/.drillx/test-runs \
    && chown -R drillx:drillx /app/.drillx \
    && chmod 0750 /app/.drillx

# ---------------------------------------------------------------- app (default)
FROM base AS app
USER drillx
EXPOSE 8000
# Exit 0 only for HTTP 200 with {"status": "ok"}; standard library only, 3 s timeout.
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import json,sys,urllib.request as u; r=u.urlopen('http://127.0.0.1:8000/api/health', timeout=3); sys.exit(0 if r.status == 200 and json.load(r) == {'status': 'ok'} else 1)"]
# Inside the container only: listen on all container interfaces so the published
# port works. compose.yaml publishes it on the host loopback (127.0.0.1) only.
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8000"]

# ---------------------------------------------------------------- test
# Disposable test image: the application plus tests and test-only tools.
FROM base AS test
COPY --chown=root:root --chmod=a+rX,go-w requirements-dev.txt pytest.ini ./
RUN python -m pip install --no-cache-dir -r requirements-dev.txt
# Some supplied QC fixtures are owner-only (0600) on the host; normalise on copy.
COPY --chown=root:root --chmod=a+rX,go-w tests/ ./tests/
COPY --chown=root:root --chmod=a+rX,go-w scripts/ ./scripts/
COPY --chown=root:root --chmod=a+rX,go-w docs/ ./docs/
COPY --chown=root:root --chmod=a+rX,go-w README.md Dockerfile compose.yaml .dockerignore Makefile ./
USER drillx
# pytest writes its cache and temporary files outside the read-only app tree.
ENV HOME=/tmp
CMD ["python", "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider"]
