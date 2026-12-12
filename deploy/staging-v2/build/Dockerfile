ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70
FROM ${PYTHON_IMAGE} AS dependencies
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
COPY deploy/staging-v2/build/requirements.lock /tmp/requirements.lock
COPY .wheelhouse /opt/wheelhouse
RUN --network=none pip install --no-compile --no-cache-dir --prefix=/install --no-index --only-binary=:all: --require-hashes --find-links=/opt/wheelhouse -r /tmp/requirements.lock
FROM ${PYTHON_IMAGE}
ARG LENSFLOW_SOURCE_SHA256
LABEL org.lensflow.source.format=LENSFLOW_SOURCE_MANIFEST_V2 org.lensflow.source.sha256=${LENSFLOW_SOURCE_SHA256}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend:/app
WORKDIR /app/backend
COPY --from=dependencies /install /usr/local
COPY backend /app/backend
COPY scripts/staging_v2 /app/scripts/staging_v2
COPY deploy/staging-v2 /app/deploy/staging-v2
COPY lensflow-source-manifest-v2.json /app/lensflow-source-manifest-v2.json
RUN --network=none python -m scripts.staging_v2.runtime verify --expected-source "$LENSFLOW_SOURCE_SHA256" \
    && groupadd --gid 10001 lensflow && useradd --uid 10001 --gid 10001 --no-create-home lensflow \
    && mkdir -p /srv/lensflow/media /srv/lensflow/media.lensflow-cache \
    && chown 10001:10001 /srv/lensflow/media /srv/lensflow/media.lensflow-cache
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "scripts.staging_v2.runtime", "serve"]
