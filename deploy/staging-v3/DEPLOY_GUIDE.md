# LensFlow Staging V3 部署执行指南

**生成时间：** 2026-11-01  
**目标服务器：** root@8.138.5.87  
**部署目录：** /opt/lensflow-staging-v3

---

## 当前状态

- ✅ 阶段A完成：所有发布材料已确认可访问
  - 三份 Docker 归档 SHA256 全部验证通过
  - Compose 文件、init-db.sh、nginx.conf 已确认
  - Alembic 迁移脚本（revision d0f2a4b6c878）已确认
  - 后端源码和 scripts/staging_v2 已确认
- ⚠️ 阶段B阻断：SSH 需要密码认证，无法在非交互式环境执行

## 阻断原因

SSH 连接 `root@8.138.5.87` 使用密码认证（无私钥文件）。  
CodeArts 的 bash 工具无法交互式输入密码。  
根据安全要求，不在聊天中索取密码。

## 解决方案

以下命令需要在**你的终端**中手动执行。  
所有部署文件已准备好，你只需执行 3 步即可完成部署。

---

## 执行步骤

### 步骤 1：上传部署文件到服务器

在你的终端中执行：

```bash
# 创建远端目录
ssh root@8.138.5.87 "mkdir -p /opt/lensflow-staging-v3/archives /opt/lensflow-staging-v3/config"

# 上传三份 Docker 归档（约 296MB，可能需要几分钟）
scp C:/Users/Chase/Desktop/LensFlow/artifacts/staging-build/v3-20261031-003440-pool-fix/build/lensflow-api.docker.tar root@8.138.5.87:/opt/lensflow-staging-v3/archives/
scp C:/Users/Chase/Desktop/LensFlow/artifacts/staging-build/v3-20261031-003440-pool-fix/build/postgres16.docker.tar root@8.138.5.87:/opt/lensflow-staging-v3/archives/
scp C:/Users/Chase/Desktop/LensFlow/artifacts/staging-build/v3-20261031-003440-pool-fix/build/nginx.docker.tar root@8.138.5.87:/opt/lensflow-staging-v3/archives/

# 上传部署脚本
scp C:/Users/Chase/Desktop/LensFlow/deploy/staging-v3/remote-deploy.sh root@8.138.5.87:/opt/lensflow-staging-v3/
scp C:/Users/Chase/Desktop/LensFlow/deploy/staging-v3/remote-smoke-test.sh root@8.138.5.87:/opt/lensflow-staging-v3/
```

### 步骤 2：执行远端部署

```bash
# 在服务器上执行部署脚本
ssh root@8.138.5.87 "chmod +x /opt/lensflow-staging-v3/remote-deploy.sh && bash /opt/lensflow-staging-v3/remote-deploy.sh"
```

这个脚本会自动完成：
1. 服务器预检（Docker、磁盘、内存、端口、原服务）
2. 验证归档 SHA256
3. 导入三份 Docker 镜像
4. 创建隔离网络和 Volume
5. 生成 .env、init-db.sh、nginx.conf、docker-compose.yml
6. 启动 PostgreSQL
7. 执行 Alembic 迁移
8. 启动 FastAPI 和 Nginx
9. 健康检查
10. 验证原服务未受影响

### 步骤 3：执行业务 Smoke Test

```bash
# 在服务器上执行 Smoke Test
ssh root@8.138.5.87 "chmod +x /opt/lensflow-staging-v3/remote-smoke-test.sh && bash /opt/lensflow-staging-v3/remote-smoke-test.sh"
```

### 步骤 4（可选）：通过 SSH 隧道本地访问

```bash
# 建立 SSH 隧道
ssh -L 18000:127.0.0.1:47115 root@8.138.5.87

# 在另一个终端中访问
curl http://127.0.0.1:18000/health
curl http://127.0.0.1:18000/ready
```

---

## 部署配置摘要

| 项目 | 值 |
|------|-----|
| Namespace | `lensflow_s1_de6826c95049bd23` |
| 部署目录 | `/opt/lensflow-staging-v3` |
| 回环端口 | `127.0.0.1:47115` |
| API 镜像 | `sha256:8df4b957...` |
| PG 镜像 | `sha256:f4610795...` |
| Nginx 镜像 | `sha256:47928bf6...` |
| 源码 SHA | `0e7ea60a...` |
| API 内存限制 | 768MiB |
| PG 内存限制 | 512MiB |
| Nginx 内存限制 | 64MiB |
| PG max_connections | 20 |
| API workers | 1 |
| DB pool_size | 2 |

## 安全边界

- ✅ PostgreSQL 不暴露公网
- ✅ API 不直接暴露公网
- ✅ Nginx 仅绑定 127.0.0.1:47115
- ✅ 不修改原 80/443 端口
- ✅ 不修改原网站 Nginx
- ✅ 不修改 baota_net
- ✅ 不修改其他项目
- ✅ 不执行 docker system prune
- ✅ 不删除未知资源

## 回退操作

如需停止部署：

```bash
ssh root@8.138.5.87 "cd /opt/lensflow-staging-v3 && docker compose --env-file .env down"
```

**注意：** 不会删除 Volume（pgdata、media），数据保留。

如需完全清理（谨慎）：

```bash
ssh root@8.138.5.87 "cd /opt/lensflow-staging-v3 && docker compose --env-file .env down -v && docker network rm lensflow_s1_de6826c95049bd23_isolated lensflow_s1_de6826c95049bd23_edge"
```

---

## 文件位置

| 文件 | 路径 |
|------|------|
| 部署脚本 | `deploy/staging-v3/remote-deploy.sh` |
| Smoke Test | `deploy/staging-v3/remote-smoke-test.sh` |
| .env 模板 | `deploy/staging-v3/.env` |
| Compose 文件 | `deploy/staging-v3/compose.local.yml` |
| Docker 归档 | `artifacts/staging-build/v3-20261031-003440-pool-fix/build/` |
| 部署配置 | `.codeartsdoer/deploy-config.json` |