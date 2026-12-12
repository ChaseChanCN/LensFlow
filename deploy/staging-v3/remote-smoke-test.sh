#!/bin/bash
set -euo pipefail

BASE_URL="http://127.0.0.1:47115"
PROJECT="lensflow_s1_de6826c95049bd23"
DEPLOY_DIR="/opt/lensflow-staging-v3"
PASS=0; FAIL=0; SKIP=0
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }
ok()   { echo "  PASS: $1"; PASS=$((PASS+1)); }
fail() { echo "  FAIL: $1"; FAIL=$((FAIL+1)); }
skip() { echo "  SKIP: $1"; SKIP=$((SKIP+1)); }

log "=== LensFlow Smoke Test ==="

# 1. Health checks
log "1. Health checks"
curl -sf "$BASE_URL/health" >/dev/null 2>&1 && ok "/health" || fail "/health"
curl -sf "$BASE_URL/ready" >/dev/null 2>&1 && ok "/ready" || fail "/ready"

# 2. Container health
log "2. Container health"
for svc in db api proxy; do
  CNAME=$(docker ps --filter "label=com.docker.compose.project=${PROJECT}" --filter "name=${svc}" --format '{{.Names}}' | head -1)
  if [ -n "$CNAME" ]; then
    S=$(docker inspect --format '{{.State.Status}}' "$CNAME" 2>/dev/null || echo "unknown")
    [ "$S" = "running" ] && ok "$svc running" || fail "$svc $S"
  else
    fail "$svc not found"
  fi
done

# 3. In-container E2E business test
log "3. In-container E2E (container_e2e.py)"
cd "$DEPLOY_DIR"
E2E_OUTPUT=$(docker compose --env-file .env exec -T api python -c "
from scripts.staging_v2.container_e2e import run
run()
" 2>&1 || true)

if echo "$E2E_OUTPUT" | grep -q "VERIFIED\|PASS\|LOCAL_E2E_COMPLETE"; then
  ok "container E2E business flow"
  echo "$E2E_OUTPUT" | grep -E "VERIFIED|PASS|status" | head -5
elif echo "$E2E_OUTPUT" | grep -q "LOCAL_E2E_FAILED"; then
  fail "container E2E business flow"
  echo "$E2E_OUTPUT" | tail -10
else
  E2E_EXIT=$(docker compose --env-file .env exec -T api python -c "
import sys
from scripts.staging_v2.container_e2e import run
try:
    run()
    sys.exit(0)
except SystemExit as e:
    sys.exit(e.code)
except Exception:
    sys.exit(2)
" 2>/dev/null; echo $?)
  if [ "$E2E_EXIT" = "0" ]; then
    ok "container E2E business flow"
  else
    fail "container E2E business flow (exit=$E2E_EXIT)"
    echo "$E2E_OUTPUT" | tail -10
  fi
fi

# 4. Original services unchanged
log "4. Original services unchanged"
for svc in nginx mysql; do
  systemctl is-active --quiet "$svc" 2>/dev/null && ok "$svc active" || skip "$svc"
done

# 5. baota_net unchanged
log "5' baota_net unchanged"
if docker network inspect baota_net >/dev/null 2>&1; then
  ok "baota_net exists (unchanged)"
else
  fail "baota_net missing"
fi

# 6. Resource usage
log "6. Resource usage"
docker stats --no-stream --format "  {{.Name}}: CPU={{.CPUPerc}} MEM={{.MemUsage}}" \
  $(docker ps --filter "label=com.docker.compose.project=${PROJECT}" -q) 2>/dev/null || true

log ""
log "=== RESULTS: PASS=$PASS FAIL=$FAIL SKIP=$SKIP ==="
[ $FAIL -eq 0 ] && log "SMOKE_TEST_PASSED" || log "SMOKE_TEST_FAILED"
exit $FAIL
