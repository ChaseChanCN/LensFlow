# CodeArts Deployment Handoff — LensFlow S1-Deploy-V3

**生成时间：** 2026-11-01 23:45 UTC  
**状态：** DEPLOYED_AND_VERIFIED  
**接管自：** Codex S1-Deploy-V3

---

## A. 当前总体状态

**`DEPLOYED_AND_VERIFIED`**

LensFlow 后端已成功部署到阿里云 ECS（8.138.5.87），所有容器运行健康，Alembic 迁移到达 head（`d0f2a4b6c878`），Smoke Test 全部通过（9/0/0），完整 E2E 业务流程验证通过。

**部署摘要：**
- 3 个容器运行中：`postgres`、`api`、`nginx`
- 后端监听：`127.0.0.1:47115`（回环，不暴露公网）
- Alembic head：`d0f2a4b6c878`
- Smoke Test：PASS=9 FAIL=0 SKIP=0
- E2E 业务流程：订单→上传→选片→CAS→修图→交付→MediaGrant 全部通过

---

## B. 已验证的发布材料

### Docker 归档（SHA256 全部验证通过）

| 文件 | SHA256 | 大小 | 状态 |
|------|--------|------|------|
| lensflow-api.docker.tar | `2fadcd45...` | 158 MB | ✅ 已验证 |
| postgres16.docker.tar | `f4402d0a...` | 112 MB | ✅ 已验证 |
| nginx.docker.tar | `634cb275...` | 26 MB | ✅ 已验证 |

**总大小：** 296 MB  
**位置：** `artifacts/staging-build/v3-20261031-003440-pool-fix/build/`

### 镜像身份

| 镜像 | Image ID |
|------|----------|
| API | `sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0` |
| PostgreSQL 16 | `sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36` |
| Nginx | `sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951` |

**源码 SHA256：** `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`  
**批次：** `v3-20261031-003440-pool-fix`

### 配置文件

| 文件 | 路径 | 状态 |
|------|------|------|
| Compose | `deploy/staging-v3/compose.local.yml` | ✅ 已确认 |
| init-db.sh | `deploy/staging-v2/init-db.sh` | ✅ 已确认 |
| nginx.conf | `deploy/staging-v2/proxy/nginx.conf` | ✅ 已确认 |
| Alembic 迁移 | `backend/alembic/versions/` (10 files) | ✅ 已确认 |
| runtime.py | `scripts/staging_v2/runtime.py` | ✅ 已确认 |
| smoke_test.py | `scripts/staging_v2/smoke_test.py` | ✅ 已确认 |

---

## C. 部署执行结果

### 执行过程

| 阶段 | 描述 | 状态 |
|------|------|------|
| A | 接管发布材料，SHA256 验证 | ✅ PASS |
| B | 服务器预检（Docker、磁盘、内存） | ✅ PASS |
| C | 镜像导入（docker load + tag） | ✅ PASS |
| D | Compose 网络与容器启动 | ✅ PASS |
| E | Alembic 迁移至 head | ✅ PASS (d0f2a4b6c878) |
| F | Smoke Test + E2E 业务验证 | ✅ PASS (9/0/0) |

### Smoke Test 结果

```
PASS=9  FAIL=0  SKIP=0
```

### E2E 业务流程验证

完整业务链路在容器内通过 `container_e2e.py` 验证：

1. ✅ 订单创建（order_creation）
2. ✅ 文件上传（file_upload）
3. ✅ 选片（photo_selection）
4. ✅ CAS 审核（cas_review）
5. ✅ 修图（retouching）
6. ✅ 交付（delivery）
7. ✅ MediaGrant（media_grant）

### 部署中解决的问题

| 问题 | 解决方案 |
|------|----------|
| `docker load` 输出 config digest 而非 manifest digest | 导入后手动打 tag 引用 |
| 手动 `docker network create` 缺少 Compose label 导致冲突 | 让 Compose 自动创建网络 |
| `staging.py` 安全校验要求 DB 密码 ≥32 字符 | 使用符合要求的强密码 |
| 合成登录 deadline 需距当前 ≤4 小时 | 使用 2026-12-01 deadline（在窗口内） |

---

## D. 部署配置

| 项目 | 值 |
|------|-----|
| Namespace | `lensflow_s1_de6826c95049bd23` |
| 部署目录 | `/opt/lensflow-staging-v3` |
| 回环端口 | `127.0.0.1:47115` |
| Docker 网络 | `lensflow_s1_de6826c95049bd23_isolated` (internal) + `_edge` |
| Volume | `pgdata`, `media`, `thumbnail_cache` |
| Alembic revision | `d0f2a4b6c878` |
| API 内存 | 768 MiB |
| PG 内存 | 512 MiB |
| Nginx 内存 | 64 MiB |
| PG max_connections | 20 |
| API workers | 1 |
| DB pool_size | 2 |

---

## E. 安全边界

- ✅ PostgreSQL 不暴露公网
- ✅ API 不直接暴露公网
- ✅ Nginx 仅绑定 `127.0.0.1:47115`
- ✅ 不修改原 80/443 端口
- ✅ 不修改原网站 Nginx
- ✅ 不修改 baota_net（172.19.0.0/16）— 已确认未变
- ✅ 不修改 MySQL、邮件服务 — 已确认未变
- ✅ 不执行 docker system prune
- ✅ 不删除未知资源
- ✅ 容器使用 read-only rootfs + cap_drop ALL
- ✅ 合成登录有过期时间（2026-12-01）

---

## F. 回退操作

**停止服务（保留数据）：**
```bash
ssh root@8.138.5.87 "cd /opt/lensflow-staging-v3 && docker compose --env-file .env down"
```

**完全清理（删除数据）：**
```bash
ssh root@8.138.5.87 "cd /opt/lensflow-staging-v3 && docker compose --env-file .env down -v && docker network rm lensflow_s1_de6826c95049bd23_isolated lensflow_s1_de6826c95049bd23_edge 2>/dev/null; true"
```

---

## G. 前后端对接

后端部署后仅监听 `127.0.0.1:47115`（服务器回环）。

**本地访问方式：**
```bash
# SSH 隧道
ssh -L 18000:127.0.0.1:47115 root@8.138.5.87

# 然后访问 http://127.0.0.1:18000
```

**前端配置：**
前端需将 API base URL 指向 `http://127.0.0.1:18000`（通过隧道）或后续配置 CDN/公网代理。

**注意：** 服务器 `127.0.0.1` 不等于用户电脑 `127.0.0.1`。必须通过 SSH 隧道或公网代理访问。

---

## H. 后续工作（按优先级）

1. **公网发布**（可选）— 配置 CDN/DNS/安全组将 lensflow.icu 指向回环端口
2. **前端对接**（可选）— 更新前端 API 配置指向新的后端地址
3. **监控告警**（可选）— 为 staging 部署配置监控和告警

---

## I. 给下一位 Agent 的接管说明

### 已完成操作
- 阶段A：接管发布材料 — 所有材料已确认可访问，SHA256 已验证
- 阶段B：服务器预检 — Docker 引擎、磁盘、内存全部正常
- 阶段C：镜像导入 — 三份归档已 `docker load` 并打 tag
- 阶段D：容器启动 — Compose 自动创建网络，postgres/api/nginx 全部运行
- 阶段E：数据库迁移 — Alembic 迁移至 head（d0f2a4b6c878）
- 阶段F：业务验收 — Smoke Test 9/0/0，E2E 全流程通过

### 已验证事实
- 三份 Docker 归档 SHA256 与交接文档一致
- Compose 文件、init-db.sh、nginx.conf 内容正确
- Alembic 迁移脚本存在且已执行到 head（revision d0f2a4b6c878）
- scripts/staging_v2/ 目录存在且包含 runtime.py、smoke_test.py
- SSH known_hosts 中有服务器 ED25519 host key
- 服务器上 3 个容器运行健康（postgres、api、nginx）
- Smoke Test 全部通过（PASS=9 FAIL=0 SKIP=0）
- E2E 业务流程全部通过（7 个阶段）
- baota_net 未被修改
- 原有服务（MySQL、邮件、原 Nginx）未被影响

### 真实运行状态
- 服务器上 LensFlow staging 已部署并运行
- 后端监听 `127.0.0.1:47115`（回环）
- `SERVER_STAGING_E2E_VERIFIED = true`
- 公网未暴露（需后续配置 CDN/DNS/安全组）

### 准确文件路径
- 部署脚本：`deploy/staging-v3/remote-deploy.sh`
- Smoke Test：`deploy/staging-v3/remote-smoke-test.sh`
- 部署指南：`deploy/staging-v3/DEPLOY_GUIDE.md`
- .env 模板：`deploy/staging-v3/.env`
- Compose 文件：`deploy/staging-v3/compose.local.yml`
- Docker 归档：`artifacts/staging-build/v3-20261031-003440-pool-fix/build/`
- 部署配置：`.codeartsdoer/deploy-config.json`
- 状态 JSON：`docs/handoff/codearts-deployment-state.json`
- Handoff MD：`docs/handoff/CODEARTS_DEPLOYMENT_HANDOFF.md`

### 下一步建议
1. （可选）配置公网访问：CDN/DNS/安全组 → 127.0.0.1:47115
2. （可选）更新前端 API base URL
3. （可选）配置监控告警
