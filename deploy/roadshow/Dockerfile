# API-only tenant patch on the verified M2-R2 runtime/dependency layers.
# No PG/Nginx rebuild, package installation or network access during build.
ARG BASE_IMAGE=lensflow-m2-auth:933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f
FROM ${BASE_IMAGE}
USER root
ARG LENSFLOW_SOURCE_SHA256
LABEL org.lensflow.source.sha256=${LENSFLOW_SOURCE_SHA256} org.lensflow.release=roadshow-b2b2c
RUN --network=none rm -rf /app/backend/app /app/backend/alembic
COPY backend/app /app/backend/app
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini backend/pyproject.toml /app/backend/
COPY deploy/staging-v2 /app/deploy/staging-v2
COPY scripts/staging_v2 /app/scripts/staging_v2
COPY lensflow-source-manifest-v2.json /app/lensflow-source-manifest-v2.json
RUN --network=none python -m scripts.staging_v2.runtime verify --expected-source "$LENSFLOW_SOURCE_SHA256"
USER 10001:10001
CMD ["python", "-m", "scripts.staging_v2.runtime", "serve"]
