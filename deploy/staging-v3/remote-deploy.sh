#!/bin/bash
set -euo pipefail

# ============================================================
# LensFlow Staging V3 远端部署脚本
# 生成时间: 2026-11-01
# 目标服务器: root@8.138.5.87
# 部署目录: /opt/lensflow-staging-v3
# ============================================================

# --- 配置 ---
DEPLOY_DIR="/opt/lensflow-staging-v3"
NAMESPACE="lensflow_s1_de6826c95049bd23"
OWNER_MARKER="s1-owned:716a8c96d9042d781b20281c7bf910815541c29f634a812b7285442b9907dd33"
DB_PASSWORD="tgfb0OE39WRn6abfW5OzgqvAaZ5jmBQKpQ6c"
ADMIN_PASSWORD="L2zfIpQocbgwM8QDdF69jCMUkpdBSLFaQDwu"
JWT_SECRET="e0f04924ebd0de709a10f5c1951895c96cea279041373de7a74c1ffee349a3d7"
HTTP_PORT="47115"
SOURCE_SHA="0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
SYNTHETIC_EXPIRES="2026-11-01T18:23:30Z"

# 镜像 tag（导入后打标签用）
API_TAG="lensflow-api:v3"
PG_TAG="lensflow-pg16:v3"
NGINX_TAG="lensflow-nginx:v3"

# 归档 SHA256
API_TAR_SHA="2fadcd45be376460387be9d012877a1697d86759a4d2ff04f9998af7a3acdcf8"
PG_TAR_SHA="f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3"
NGINX_TAR_SHA="634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6"

# --- 辅助函数 ---
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }
err() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] ERROR: $*" >&2; }

# --- 步骤 0: 预检 ---
log "=== 步骤 0: 服务器预检 ==="

# 0.1 主机身份
HOSTNAME=$(hostname)
log "主机名: $HOSTNAME"

# 0.2 Docker 服务
if ! systemctl is-active --quiet docker; then
    err "Docker 服务未运行"
    exit 1
fi
DOCKER_VERSION=$(docker version --format '{{.Server.Version}}')
ENGINE_ID=$(docker info --format '{{.ID}}')
log "Docker 版本: $DOCKER_VERSION"
log "Engine ID: $ENGINE_ID"

# 0.3 容器/镜像/网络现状
CONTAINER_COUNT=$(docker ps -a --format '{{.ID}}' | wc -l)
IMAGE_COUNT=$(docker images --format '{{.ID}}' | wc -l)
NETWORK_COUNT=$(docker network ls --format '{{.ID}}' | wc -l)
log "当前容器数: $CONTAINER_COUNT, 镜像数: $IMAGE_COUNT, 网络数: $NETWORK_COUNT"

# 0.4 baota_net 检查
if docker network inspect baota_net >/dev/null 2>&1; then
    BAOTA_SUBNET=$(docker network inspect baota_net --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}')
    log "baota_net 存在, 子网: $BAOTA_SUBNET (受保护, 不修改)"
fi

# 0.5 磁盘空间
AVAILABLE_DISK=$(df -BG /opt --output=avail 2>/dev/null | tail -1 | tr -dc '0-9')
log "可用磁盘: ${AVAILABLE_DISK}GB"
if [ "${AVAILABLE_DISK}" -lt 5 ]; then
    err "磁盘空间不足 5GB"
    exit 1
fi

# 0.6 内存
AVAILABLE_MEM=$(free -m | awk '/^Mem:/{print $7}')
log "可用内存: ${AVAILABLE_MEM}MB"

# 0.7 端口冲突检查
if ss -tlnp | grep ":${HTTP_PORT} " >/dev/null 2>&1; then
    err "端口 ${HTTP_PORT} 已被占用"
    exit 1
fi
log "端口 ${HTTP_PORT} 可用"

# 0.8 原服务健康检查
for svc in nginx mysql sshd; do
    if systemctl is-active --quiet "$svc" 2>/dev/null; then
        log "原服务 $svc: active (不修改)"
    fi
done

log "=== 预检通过 ==="

# --- 步骤 1: 创建部署目录 ---
log "=== 步骤 1: 创建部署目录 ==="
mkdir -p "${DEPLOY_DIR}"
mkdir -p "${DEPLOY_DIR}/archives"
mkdir -p "${DEPLOY_DIR}/config"
log "部署目录: ${DEPLOY_DIR}"

# --- 步骤 2: 验证归档 SHA256 ---
log "=== 步骤 2: 验证归档完整性 ==="

for archive in lensflow-api.docker.tar postgres16.docker.tar nginx.docker.tar; do
    ARCHIVE_PATH="${DEPLOY_DIR}/archives/${archive}"
    if [ ! -f "$ARCHIVE_PATH" ]; then
        err "归档文件不存在: ${ARCHIVE_PATH}"
        err "请先通过 scp 上传三份 Docker 归档到 ${DEPLOY_DIR}/archives/"
        exit 1
    fi
done

# 验证 SHA256
ACTUAL_API_SHA=$(sha256sum "${DEPLOY_DIR}/archives/lensflow-api.docker.tar" | awk '{print $1}')
ACTUAL_PG_SHA=$(sha256sum "${DEPLOY_DIR}/archives/postgres16.docker.tar" | awk '{print $1}')
ACTUAL_NGINX_SHA=$(sha256sum "${DEPLOY_DIR}/archives/nginx.docker.tar" | awk '{print $1}')

if [ "$ACTUAL_API_SHA" != "$API_TAR_SHA" ]; then
    err "API 归档 SHA 不匹配: 期望 $API_TAR_SHA, 实际 $ACTUAL_API_SHA"
    exit 1
fi
if [ "$ACTUAL_PG_SHA" != "$PG_TAR_SHA" ]; then
    err "PG 归档 SHA 不匹配: 期望 $PG_TAR_SHA, 实际 $ACTUAL_PG_SHA"
    exit 1
fi
if [ "$ACTUAL_NGINX_SHA" != "$NGINX_TAR_SHA" ]; then
    err "Nginx 归档 SHA 不匹配: 期望 $NGINX_TAR_SHA, 实际 $ACTUAL_NGINX_SHA"
    exit 1
fi
log "所有归档 SHA256 验证通过"

# --- 步骤 3: 导入 Docker 镜像 ---
log "=== 步骤 3: 导入 Docker 镜像 ==="

log "导入 API 镜像..."
API_LOADED_ID=$(docker load -i "${DEPLOY_DIR}/archives/lensflow-api.docker.tar" 2>&1 | grep -oP 'sha256:\K[a-f0-9]+' | head -1)
API_IMAGE_ID="sha256:${API_LOADED_ID}"
log "API image ID: ${API_IMAGE_ID}"
docker tag "${API_IMAGE_ID}" "${API_TAG}"

log "导入 PostgreSQL 镜像..."
PG_LOADED_ID=$(docker load -i "${DEPLOY_DIR}/archives/postgres16.docker.tar" 2>&1 | grep -oP 'sha256:\K[a-f0-9]+' | head -1)
PG_IMAGE_ID="sha256:${PG_LOADED_ID}"
log "PG image ID: ${PG_IMAGE_ID}"
docker tag "${PG_IMAGE_ID}" "${PG_TAG}"

log "导入 Nginx 镜像..."
NGINX_LOADED_ID=$(docker load -i "${DEPLOY_DIR}/archives/nginx.docker.tar" 2>&1 | grep -oP 'sha256:\K[a-f0-9]+' | head -1)
NGINX_IMAGE_ID="sha256:${NGINX_LOADED_ID}"
log "Nginx image ID: ${NGINX_IMAGE_ID}"
docker tag "${NGINX_IMAGE_ID}" "${NGINX_TAG}"

# 验证镜像已导入
docker image inspect "${API_TAG}" >/dev/null 2>&1 || { err "API 镜像导入失败"; exit 1; }
docker image inspect "${PG_TAG}" >/dev/null 2>&1 || { err "PG 镜像导入失败"; exit 1; }
docker image inspect "${NGINX_TAG}" >/dev/null 2>&1 || { err "Nginx 镜像导入失败"; exit 1; }
log "所有镜像导入并打标签成功"

# --- 步骤 4: Docker 网络（由 Compose 自动创建） ---
log "=== 步骤 4: 网络规划（Compose 自动创建） ==="

NETWORK_NAME="${NAMESPACE}_isolated"
EDGE_NETWORK="${NAMESPACE}_edge"

# 清理可能残留的旧网络（上次失败遗留）
for net in "$NETWORK_NAME" "$EDGE_NETWORK"; do
    if docker network inspect "$net" >/dev/null 2>&1; then
        docker network rm "$net" >/dev/null 2>&1 && log "清理残留网络: $net" || log "网络 $net 清理跳过（可能在使用中）"
    fi
done
log "网络将由 Compose 自动创建: $NETWORK_NAME (internal), $EDGE_NETWORK"

# --- 步骤 5: 生成配置文件 ---
log "=== 步骤 5: 生成配置文件 ==="

# 5.1 .env 文件
cat > "${DEPLOY_DIR}/.env" << EOF
S1_NAMESPACE=${NAMESPACE}
S1_OWNER_MARKER=${OWNER_MARKER}
S1_DB_PASSWORD=${DB_PASSWORD}
S1_ADMIN_PASSWORD=${ADMIN_PASSWORD}
S1_JWT=${JWT_SECRET}
S1_API_IMAGE=${API_TAG}
S1_PG_IMAGE=${PG_TAG}
S1_NGINX_IMAGE=${NGINX_TAG}
S1_HTTP_PORT=${HTTP_PORT}
S1_SOURCE_SHA=${SOURCE_SHA}
LENSFLOW_SOURCE_SHA256=${SOURCE_SHA}
S1_SYNTHETIC_EXPIRES_AT=${SYNTHETIC_EXPIRES}
S1_WORKERS=1
EOF
log "生成 .env 文件"

# 5.2 init-db.sh
cat > "${DEPLOY_DIR}/config/init-db.sh" << 'INITEOF'
#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 \
  --set app_user="$S1_DB_USER" --set app_password="$S1_DB_PASSWORD" --set app_db="$S1_DB_NAME" --set marker="$S1_OWNER_MARKER" <<'SQL'
CREATE ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'app_password';
CREATE DATABASE :"app_db" OWNER :"app_user" TEMPLATE template0 ENCODING 'UTF8';
COMMENT ON DATABASE :"app_db" IS :'marker';
REVOKE ALL ON DATABASE :"app_db" FROM PUBLIC;
SQL
INITEOF
chmod +x "${DEPLOY_DIR}/config/init-db.sh"
log "生成 init-db.sh"

# 5.3 nginx.conf
cat > "${DEPLOY_DIR}/config/nginx.conf" << 'NGINXEOF'
pid /tmp/nginx.pid;
error_log /dev/null crit;
events { worker_connections 128; }
http {
  client_body_temp_path /tmp/body;
  proxy_temp_path /tmp/proxy;
  fastcgi_temp_path /tmp/fastcgi;
  uwsgi_temp_path /tmp/uwsgi;
  scgi_temp_path /tmp/scgi;
  log_format staging escape=json '{"request_id":"$request_id","status":$status,"duration":$request_time}';
  access_log /dev/stdout staging;
  server_tokens off;
  client_max_body_size 101m;
  client_body_timeout 20s;
  send_timeout 30s;
  upstream backend { server api:8000; keepalive 4; }
  server {
    listen 8080 default_server;
    server_name _;
    if ($host !~ ^(localhost|127\.0\.0\.1|proxy)$) { return 400; }
    location = /docs { return 404; }
    location = /redoc { return 404; }
    location = /openapi.json { return 404; }
    location / {
      proxy_pass http://backend;
      proxy_http_version 1.1;
      proxy_set_header Connection "";
      proxy_set_header Host localhost;
      proxy_set_header X-Request-ID $request_id;
      proxy_set_header X-Forwarded-For "";
      proxy_set_header X-Forwarded-Proto "";
      proxy_set_header Authorization $http_authorization;
      proxy_redirect off;
      proxy_intercept_errors off;
      proxy_cache off;
      proxy_buffering off;
      proxy_hide_header X-Content-Type-Options;
      proxy_read_timeout 30s;
      add_header X-Content-Type-Options nosniff always;
      add_header X-LensFlow-Environment staging always;
    }
  }
}
NGINXEOF
log "生成 nginx.conf"

# 5.4 docker-compose.yml
cat > "${DEPLOY_DIR}/docker-compose.yml" << COMPOSEEOF
name: ${NAMESPACE}
x-env: &env
  APP_ENV: staging
  APP_DEBUG: 'false'
  DB_TYPE: postgresql
  DB_PG_DRIVER: psycopg2
  DB_PG_HOST: db
  DB_PG_PORT: '5432'
  DB_PG_NAME: ${NAMESPACE}_app
  DB_PG_USER: ${NAMESPACE}_app
  DB_PG_PASSWORD: \${S1_DB_PASSWORD}
  DB_POOL_SIZE: '2'
  DB_MAX_OVERFLOW: '0'
  DB_POOL_TIMEOUT_SECONDS: '5'
  DB_CONNECT_TIMEOUT_SECONDS: '5'
  JWT_SECRET_KEY: \${S1_JWT}
  STORAGE_TYPE: local
  STORAGE_LOCAL_PATH: /srv/lensflow/media
  AUTH_LEGACY_PASSWORD_ENABLED: 'false'
  STAGING_SYNTHETIC_LOGIN_ENABLED: 'true'
  STAGING_SYNTHETIC_LOGIN_EXPIRES_AT: '\${S1_SYNTHETIC_EXPIRES_AT}'
  SMS_ENABLED: 'false'
  WECHAT_AUTH_ENABLED: 'false'
  WECHAT_APP_SECRET: ''
  WECHAT_AUTH_PEPPER: ''
  NOTIFICATIONS_ENABLED: 'false'
  BARK_DEVICE_KEY: ''
  WECHAT_WORK_WEBHOOK_URL: ''
  OBS_AK: ''
  OBS_SK: ''
  OBS_BUCKET: ''
  CORS_ORIGINS: ''
  S1_NAMESPACE: ${NAMESPACE}
  S1_OWNER_MARKER: \${S1_OWNER_MARKER}
  S1_WORKERS: '1'
  S1_SOURCE_SHA: ${SOURCE_SHA}
  LENSFLOW_SOURCE_SHA256: ${SOURCE_SHA}
  OMP_NUM_THREADS: '1'
  OPENBLAS_NUM_THREADS: '1'
x-app: &app
  image: \${S1_API_IMAGE:-lensflow-api:v3}
  pull_policy: never
  platform: linux/amd64
  environment: *env
  user: '10001:10001'
  read_only: true
  cap_drop: [ALL]
  security_opt: [no-new-privileges:true]
  tmpfs: ['/tmp:rw,noexec,nosuid,size=64m,uid=10001,gid=10001']
  volumes: [media:/srv/lensflow/media, thumbnail_cache:/srv/lensflow/media.lensflow-cache]
  networks: [isolated]
  mem_limit: 768m
  memswap_limit: 768m
  cpus: 1.0
  pids_limit: 96
  restart: unless-stopped
  stop_grace_period: 25s
  logging: {driver: json-file, options: {max-size: 5m, max-file: '3'}}
  labels:
    lensflow.s1.owner: \${S1_OWNER_MARKER}
    lensflow.v2.source: ${SOURCE_SHA}
    lensflow.deploy.generation: v3
services:
  db:
    image: \${S1_PG_IMAGE:-lensflow-pg16:v3}
    pull_policy: never
    platform: linux/amd64
    user: '70:70'
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    environment:
      POSTGRES_USER: ${NAMESPACE}_admin
      POSTGRES_PASSWORD: \${S1_ADMIN_PASSWORD}
      POSTGRES_DB: postgres
      POSTGRES_INITDB_ARGS: --encoding=UTF8 --locale=C --auth-host=scram-sha-256
      S1_DB_USER: ${NAMESPACE}_app
      S1_DB_NAME: ${NAMESPACE}_app
      S1_DB_PASSWORD: \${S1_DB_PASSWORD}
      S1_OWNER_MARKER: \${S1_OWNER_MARKER}
    command: [postgres, -c, max_connections=20, -c, shared_buffers=128MB, -c, work_mem=2MB,
              -c, maintenance_work_mem=32MB, -c, max_parallel_workers=0,
              -c, log_statement=none, -c, log_min_error_statement=panic]
    volumes: [pgdata:/var/lib/postgresql/data, './config/init-db.sh:/docker-entrypoint-initdb.d/10-s1.sh:ro']
    tmpfs: ['/tmp:rw,noexec,nosuid,size=32m,uid=70,gid=70', '/var/run/postgresql:rw,noexec,nosuid,size=4m,uid=70,gid=70']
    networks: [isolated]
    mem_limit: 512m
    memswap_limit: 512m
    cpus: 0.5
    pids_limit: 96
    restart: unless-stopped
    healthcheck:
      test: [CMD-SHELL, 'pg_isready -U "\$\$POSTGRES_USER" -d postgres']
      interval: 10s
      timeout: 3s
      retries: 6
      start_period: 20s
    logging: {driver: json-file, options: {max-size: 5m, max-file: '3'}}
    labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}', lensflow.v2.source: '${SOURCE_SHA}', lensflow.deploy.generation: v3}
  api:
    <<: *app
    depends_on: {db: {condition: service_healthy}}
    healthcheck:
      test: [CMD, python, -c, "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3)"]
      interval: 10s
      timeout: 5s
      retries: 6
      start_period: 20s
  migrate:
    <<: *app
    profiles: [tools]
    restart: 'no'
    command: [python, -m, scripts.staging_v2.runtime, migrate]
    depends_on: {db: {condition: service_healthy}}
  proxy:
    image: \${S1_NGINX_IMAGE:-lensflow-nginx:v3}
    pull_policy: never
    platform: linux/amd64
    user: '10001:10001'
    entrypoint: [nginx, -g, 'daemon off;']
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    tmpfs: ['/tmp:rw,noexec,nosuid,size=16m,uid=10001,gid=10001']
    volumes: ['./config/nginx.conf:/etc/nginx/nginx.conf:ro']
    ports: ['127.0.0.1:${HTTP_PORT}:8080']
    networks: [isolated, edge]
    mem_limit: 64m
    memswap_limit: 64m
    cpus: 0.25
    pids_limit: 48
    restart: unless-stopped
    depends_on: {api: {condition: service_healthy}}
    healthcheck:
      test: [CMD, wget, -q, -O, /dev/null, 'http://127.0.0.1:8080/health']
      interval: 10s
      timeout: 3s
      retries: 6
      start_period: 20s
    logging: {driver: json-file, options: {max-size: 5m, max-file: '3'}}
    labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}', lensflow.v2.source: '${SOURCE_SHA}', lensflow.deploy.generation: v3}
volumes:
  pgdata: {labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}'}}
  media: {labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}'}}
  thumbnail_cache: {labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}'}}
networks:
  isolated:
    internal: true
    labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}'}
  edge:
    labels: {lensflow.s1.owner: '\${S1_OWNER_MARKER}'}
COMPOSEEOF
log "生成 docker-compose.yml"

# --- 步骤 6: 启动 PostgreSQL ---
log "=== 步骤 6: 启动 PostgreSQL ==="
cd "${DEPLOY_DIR}"
docker compose --env-file .env up -d db
log "等待 PostgreSQL 就绪..."
for i in $(seq 1 30); do
    if docker compose --env-file .env exec -T db pg_isready -U "${NAMESPACE}_admin" -d postgres >/dev/null 2>&1; then
        log "PostgreSQL 就绪"
        break
    fi
    sleep 2
    if [ $i -eq 30 ]; then
        err "PostgreSQL 启动超时"
        docker compose --env-file .env logs db
        exit 1
    fi
done

# --- 步骤 7: 执行数据库迁移 ---
log "=== 步骤 7: 执行 Alembic 迁移 ==="
docker compose --env-file .env run --rm migrate 2>&1 | tail -20
MIGRATE_EXIT=$?
if [ $MIGRATE_EXIT -ne 0 ]; then
    err "数据库迁移失败 (exit code: $MIGRATE_EXIT)"
    docker compose --env-file .env logs db
    exit 1
fi
log "数据库迁移完成"

# --- 步骤 8: 启动 API 和 Nginx ---
log "=== 步骤 8: 启动 FastAPI 和 Nginx ==="
docker compose --env-file .env up -d api
log "等待 API 就绪..."
for i in $(seq 1 30); do
    if docker compose --env-file .env exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3)" >/dev/null 2>&1; then
        log "API 就绪"
        break
    fi
    sleep 2
    if [ $i -eq 30 ]; then
        err "API 启动超时"
        docker compose --env-file .env logs api
        exit 1
    fi
done

docker compose --env-file .env up -d proxy
log "等待 Nginx 就绪..."
for i in $(seq 1 15); do
    if curl -sf "http://127.0.0.1:${HTTP_PORT}/health" >/dev/null 2>&1; then
        log "Nginx 就绪"
        break
    fi
    sleep 2
    if [ $i -eq 15 ]; then
        err "Nginx 启动超时"
        docker compose --env-file .env logs proxy
        exit 1
    fi
done

# --- 步骤 9: 健康检查 ---
log "=== 步骤 9: 健康检查 ==="

# 9.1 PostgreSQL
docker compose --env-file .env exec -T db pg_isready -U "${NAMESPACE}_admin" -d postgres
log "PostgreSQL: OK"

# 9.2 API health
API_HEALTH=$(curl -sf "http://127.0.0.1:${HTTP_PORT}/health" 2>/dev/null || echo "FAIL")
log "API /health: $API_HEALTH"

# 9.3 API ready
API_READY=$(curl -sf "http://127.0.0.1:${HTTP_PORT}/ready" 2>/dev/null || echo "FAIL")
log "API /ready: $API_READY"

# 9.4 Nginx proxy
PROXY_HEALTH=$(curl -sf "http://127.0.0.1:${HTTP_PORT}/health" 2>/dev/null || echo "FAIL")
log "Nginx /health: $PROXY_HEALTH"

# --- 步骤 10: 容器状态 ---
log "=== 步骤 10: 容器状态 ==="
docker compose --env-file .env ps

# 资源使用
log "=== 资源使用 ==="
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" $(docker compose --env-file .env ps -q) 2>/dev/null || true

# --- 步骤 11: 原服务健康验证 ---
log "=== 步骤 11: 原服务健康验证 ==="
for svc in nginx mysql sshd; do
    if systemctl is-active --quiet "$svc" 2>/dev/null; then
        log "原服务 $svc: active (未受影响)"
    else
        log "原服务 $svc: $(systemctl is-active $svc 2>/dev/null || echo 'unknown')"
    fi
done

# baota_net 验证
if docker network inspect baota_net >/dev/null 2>&1; then
    log "baota_net: 存在 (未修改)"
fi

# --- 完成 ---
log "=== 部署完成 ==="
log "API 地址: http://127.0.0.1:${HTTP_PORT}"
log "健康检查: curl http://127.0.0.1:${HTTP_PORT}/health"
log "部署目录: ${DEPLOY_DIR}"
log ""
log "=== 后续操作 ==="
log "SSH 隧道: ssh -L 18000:127.0.0.1:${HTTP_PORT} root@8.138.5.87"
log "本地访问: curl http://127.0.0.1:18000/health"
log "查看日志: cd ${DEPLOY_DIR} && docker compose logs -f"
log "停止服务: cd ${DEPLOY_DIR} && docker compose down"
log ""
log "=== 镜像信息 ==="
log "API 镜像: ${API_TAG} (${API_IMAGE_ID})"
log "PG 镜像: ${PG_TAG} (${PG_IMAGE_ID})"
log "Nginx 镜像: ${NGINX_TAG} (${NGINX_IMAGE_ID})"
log "源码 SHA: ${SOURCE_SHA}"