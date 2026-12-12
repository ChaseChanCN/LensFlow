ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70
FROM ${PYTHON_IMAGE} AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY deploy/staging/requirements.lock /tmp/requirements.lock
COPY deploy/staging/verify_wheels.py /tmp/verify_wheels.py
COPY .wheelhouse /opt/wheelhouse
RUN if [ -f /opt/wheelhouse/manifest.json ]; then \
      python /tmp/verify_wheels.py && pip install --no-cache-dir --prefix=/install --no-index --find-links=/opt/wheelhouse -r /tmp/requirements.lock; \
    else pip install --no-cache-dir --prefix=/install -r /tmp/requirements.lock; fi
FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=dependencies /install /usr/local
COPY backend/app /app/app
COPY backend/alembic /app/alembic
COPY backend/alembic.ini backend/pyproject.toml /app/
COPY deploy/staging /opt/staging
COPY scripts/staging /opt/s1-tools
COPY backend/tests /opt/backend-tests/tests
COPY backend/scripts /app/scripts
RUN groupadd --gid 10001 lensflow && useradd --uid 10001 --gid 10001 --no-create-home lensflow \
    && mkdir -p /srv/lensflow/media /srv/lensflow/media.lensflow-cache \
    && chown 10001:10001 /srv/lensflow/media /srv/lensflow/media.lensflow-cache
USER 10001:10001
EXPOSE 8000
CMD ["python", "/opt/staging/entrypoint.py"]
