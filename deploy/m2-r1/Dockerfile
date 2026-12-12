# Uses the reviewed existing API dependency layer; no package install or base upgrade.
ARG BASE_IMAGE=lensflow-staging-build:0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6
FROM ${BASE_IMAGE}
USER root
ARG LENSFLOW_SOURCE_SHA256
LABEL org.lensflow.source.sha256=${LENSFLOW_SOURCE_SHA256} org.lensflow.release=m2-r1
# Remove only the old application directories inside this NEW image to avoid stale source.
RUN --network=none rm -rf /app/backend/app /app/backend/alembic
COPY backend/app /app/backend/app
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini backend/pyproject.toml /app/backend/
COPY lensflow-source-manifest-v2.json /app/lensflow-source-manifest-v2.json
RUN --network=none python -m scripts.staging_v2.runtime verify --expected-source "$LENSFLOW_SOURCE_SHA256"
USER 10001:10001
CMD ["python", "-m", "scripts.staging_v2.runtime", "serve"]
