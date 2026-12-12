# Application-only increment on the current, verified API dependency image.
# Keep the existing runtime and reviewed create_admin module; install nothing.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
ARG LENSFLOW_SOURCE_SHA256
ARG OPERATOR_SHA256
LABEL org.lensflow.source.sha256=${LENSFLOW_SOURCE_SHA256} \
      org.lensflow.operator.sha256=${OPERATOR_SHA256} \
      org.lensflow.release=continuous-auth
RUN rm -rf /app/backend/app /app/backend/alembic /app/scripts/staging_v2 /app/deploy/staging-v2
COPY backend/app /app/backend/app
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini backend/pyproject.toml /app/backend/
COPY deploy/staging-v2 /app/deploy/staging-v2
COPY scripts/staging_v2 /app/scripts/staging_v2
COPY lensflow-source-manifest-v2.json /app/lensflow-source-manifest-v2.json
COPY backend/scripts/create_admin.py /app/backend/operators/create_admin.py
RUN python -m scripts.staging_v2.runtime verify --expected-source "$LENSFLOW_SOURCE_SHA256"
RUN python -c "import hashlib,os,pathlib; p=pathlib.Path('/app/backend/operators/create_admin.py'); assert hashlib.sha256(p.read_bytes()).hexdigest()==os.environ['OPERATOR_SHA256']"
USER 10001:10001
CMD ["python", "-m", "scripts.staging_v2.runtime", "serve"]
