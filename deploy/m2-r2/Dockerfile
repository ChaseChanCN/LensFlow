# API-only patch on the verified M2-R1 dependency/runtime layers. No package install.
ARG BASE_IMAGE=lensflow-m2-auth:454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33
FROM ${BASE_IMAGE}
USER root
ARG LENSFLOW_SOURCE_SHA256
LABEL org.lensflow.source.sha256=${LENSFLOW_SOURCE_SHA256} org.lensflow.release=m2-r2
RUN --network=none rm -rf /app/backend/app /app/backend/alembic
COPY backend/app /app/backend/app
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini backend/pyproject.toml /app/backend/
COPY lensflow-source-manifest-v2.json /app/lensflow-source-manifest-v2.json
RUN --network=none python -m scripts.staging_v2.runtime verify --expected-source "$LENSFLOW_SOURCE_SHA256"
USER 10001:10001
CMD ["python", "-m", "scripts.staging_v2.runtime", "serve"]
