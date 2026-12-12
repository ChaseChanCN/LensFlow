# CodeArts Public Gateway Handoff — LensFlow S1-Public

**生成时间：** 2026-11-02 09:30 UTC
**状态：** PUBLIC_HTTP_VERIFIED
**域名：** lensflow.icu
**服务器：** 8.138.5.87

---

## 端口信息

| 服务 | 端口 | 说明 |
|------|------|------|
| **前端** | **80** | Nginx 提供静态文件，通过 `http://lensflow.icu` 访问 |
| **后端 API** | **47115** | 回环端口，不暴露公网，通过 `http://lensflow.icu/api/` 反代访问 |

**架构：同源（same-origin）** — 前端和 API 都通过端口 80 访问，无需前后端端口分离。

---

## 部署摘要

### 已完成
- ✅ 前端生产构建（`.env.production` 设 `VITE_API_BASE_URL=` 空值，同源相对路径）
- ✅ 前端产物上传至 `/www/wwwroot/lensflow.icu/`（4.7MB）
- ✅ Nginx 扩展配置 `/www/server/panel/vhost/nginx/extension/lensflow.icu/api-proxy.conf`
- ✅ Nginx 配置测试通过 + 平滑 reload
- ✅ 全部端点验证通过

### 未完成（用户后续操作）
- ⏳ CDN 配置（用户自行处理）
- ⏳ HTTPS 证书配置（通过 CDN 或 Let's Encrypt）
- ⏳ 公网 HTTPS 验收

---

## 架构

```
Browser
  │
  ▼
http://lensflow.icu (port 80)
  │
  ▼
ECS Nginx (Baota managed)
  │
  ├── /          → /www/wwwroot/lensflow.icu/ (前端静态文件)
  │                try_files $uri $uri/ /index.html (SPA fallback)
  │
  ├── /api/      → http://127.0.0.1:47115 (后端 Docker Nginx)
  │                proxy_set_header Host 127.0.0.1
  │                client_max_body_size 100m
  │
  ├── /health    → http://127.0.0.1:47115/health
  └── /ready     → http://127.0.0.1:47115/ready
                    │
                    ▼
               Docker Nginx (proxy-1)
                    │
                    ▼
                 FastAPI (api-1)
                    │
                    ▼
               PostgreSQL 16 (db-1)
```

---

## Nginx 配置

### 主配置（宝塔管理，未修改）
- 路径：`/www/server/panel/vhost/nginx/lensflow.icu.conf`
- 管理者：宝塔面板
- **未修改**，仅通过扩展配置添加功能

### 扩展配置（新增）
- 路径：`/www/server/panel/vhost/nginx/extension/lensflow.icu/api-proxy.conf`
- 内容：
  - `location /api/` → 反代至 `http://127.0.0.1:47115`
  - `location /health` → 反代至 `http://127.0.0.1:47115`
  - `location /ready` → 反代至 `http://127.0.0.1:47115`
  - `location /` → SPA fallback `try_files $uri $uri/ /index.html`
- **关键：** `proxy_set_header Host 127.0.0.1`（后端 Nginx 有 Host 白名单：`localhost|127.0.0.1|proxy`）

---

## 前端构建

- 构建环境：`frontend/.env.production`
- `VITE_API_BASE_URL=`（空值，同源相对路径）
- 构建产物：`frontend/dist/`（4.7MB）
- 上传至：`/www/wwwroot/lensflow.icu/`
- 产物中无 `localhost:8000`、`127.0.0.1:5173` 等内部地址引用

---

## 后端状态（未修改）

- Compose 项目：`lensflow_s1_de6826c95049bd23`
- 3 容器全部 healthy：
  - `lensflow_s1_de6826c95049bd23-db-1` — PostgreSQL 16
  - `lensflow_s1_de6826c95049bd23-api-1` — FastAPI
  - `lensflow_s1_de6826c95049bd23-proxy-1` — Nginx (Docker)
- Alembic head：`d0f2a4b6c878`
- 监听：`127.0.0.1:47115`（回环）
- **未重建、未重启、未修改**

---

## 验证结果

| 端点 | 状态码 | 说明 |
|------|--------|------|
| `http://lensflow.icu/` | 200 | 前端主页 |
| `http://lensflow.icu/api/v1/auth/login` (GET) | 405 | Method Not Allowed（预期） |
| `http://lensflow.icu/api/v1/auth/login` (POST) | 422 | FastAPI 验证错误（API 代理正常） |
| `http://lensflow.icu/api/v1/orders` | 401 | 未认证（API 代理正常） |
| `http://lensflow.icu/health` | 200 | 健康检查 |
| `http://lensflow.icu/ready` | 200 | 就绪检查 |
| `http://lensflow.icu/orders` | 200 | SPA 路由 fallback |
| `http://lensflow.icu/login` | 200 | SPA 路由 fallback |
| 静态资源 JS/CSS | 200 | 正常 |
| `imaginedragons.net` | 200 | 其他站点未受影响 |

---

## 原服务保护

- ✅ 宝塔主配置未修改
- ✅ 其他 server_name 未变（imaginedragons.net、fanpages.cn、xiangce.imaginedragons.net 等）
- ✅ 其他站点 80/443 正常
- ✅ baota_net 未修改
- ✅ MySQL 未修改
- ✅ Docker 后端未修改（3 容器原镜像、原配置、healthy）
- ✅ PostgreSQL 持久化卷保留

---

## 回退方法

**回退步骤：**
```bash
# 1. 删除扩展配置
ssh root@8.138.5.87 "rm /www/server/panel/vhost/nginx/extension/lensflow.icu/api-proxy.conf && nginx -t && nginx -s reload"

# 2. 恢复原始站点文件（如需要）
ssh root@8.138.5.87 "cp -r /root/lensflow-backup-*/lensflow.icu/* /www/wwwroot/lensflow.icu/"
```

**备份位置：** `/root/lensflow-backup-{timestamp}/`

---

## 后续工作

1. **配置 CDN** — 将 `lensflow.icu` CDN 源站指向 `8.138.5.87`，回源 HTTP 端口 80
2. **配置 HTTPS** — 通过 CDN 或 Let's Encrypt
3. **公网 HTTPS 验收** — 配置完成后验证 `https://lensflow.icu`

---

## 给下一位 Agent 的接管说明

### 已完成
- 前端生产构建并上传至 `/www/wwwroot/lensflow.icu/`
- Nginx 扩展配置添加 `/api/` 反代 + SPA fallback
- 全部端点验证通过（HTTP 80）
- 原服务零影响验证通过

### 未完成
- CDN 配置（用户自行处理）
- HTTPS 证书配置
- 公网 HTTPS 验收

### 准确文件路径
- 前端构建：`frontend/dist/`
- 前端生产 env：`frontend/.env.production`
- Nginx 扩展配置：`/www/server/panel/vhost/nginx/extension/lensflow.icu/api-proxy.conf`（服务器）
- 站点根目录：`/www/wwwroot/lensflow.icu/`（服务器）
- 状态 JSON：`docs/handoff/codearts-public-gateway-state.json`
- Handoff MD：`docs/handoff/CODEARTS_PUBLIC_GATEWAY_HANDOFF.md`