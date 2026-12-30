# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Wisecow container image
#
# The app is Python-stdlib-only, so a slim base image is all we need.
# The base is pinned to a specific minor version for reproducible builds;
# Dependabot / Renovate can bump it deliberately.
# ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm

# PYTHONDONTWRITEBYTECODE: no .pyc files (root filesystem is read-only in k8s)
# PYTHONUNBUFFERED:        logs reach `kubectl logs` immediately
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=4499 \
    HOST=0.0.0.0

WORKDIR /app

# Run as a dedicated non-root user.  UID 10001 matches the
# securityContext.runAsUser in k8s/deployment.yaml.
RUN groupadd --system --gid 10001 wisecow \
 && useradd --system --uid 10001 --gid wisecow --no-create-home wisecow

# Only the application source goes into the image - no tests, docs or .git.
COPY --chown=wisecow:wisecow app/wisecow.py ./wisecow.py

USER wisecow

EXPOSE 4499

# The slim image has no curl/wget, so the healthcheck uses Python itself.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:4499/healthz', timeout=2).status == 200 else 1)"

# Exec form so Python is PID 1 and receives SIGTERM directly from Kubernetes.
ENTRYPOINT ["python3", "wisecow.py"]
