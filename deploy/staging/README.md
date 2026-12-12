# LensFlow S1 隔离 Staging

本入口只用于独占合成测试资源。主项目现有 docker-compose.yml、开发数据库和客户端不受此入口管理。

使用 Python 3.12、Docker Engine/Compose；基础镜像以 digest 固定，Python 依赖见 requirements.lock。构建上下文由白名单生成，不包含 .env、Git、开发数据库或客户媒体。可选离线 wheel 包必须先通过 SHA 校验。

```powershell
python scripts/staging/staging.py init
# 使用上一步输出的唯一命名空间，不要复用其他环境名称。
python scripts/staging/staging.py preflight --namespace <namespace>
python scripts/staging/staging.py build --namespace <namespace> --confirm-owned-namespace <namespace>
python scripts/staging/staging.py up --namespace <namespace> --confirm-owned-namespace <namespace>
python scripts/staging/staging.py migrate-check --namespace <namespace> --confirm-owned-namespace <namespace>
python scripts/staging/staging.py serve --namespace <namespace> --confirm-owned-namespace <namespace>
python scripts/staging/staging.py health --namespace <namespace> --confirm-owned-namespace <namespace>
```

`up` 只启动独占 PostgreSQL；迁移是显式操作，API 启动不自动改 Schema。APP_ENV 必须为 staging，数据库 owner、OID 和随机 comment 必须匹配；非空且没有已知 Alembic revision 的库拒绝迁移。

源码更新后使用 `stage-source --namespace <namespace> --confirm-owned-namespace <namespace>`：先校验已有 Docker 资源归属，生成新的只读发布上下文并记录前后 SHA；数据库、密码和旧构建上下文保持不变。然后显式 build、migrate-check、serve。此入口不会自动降级数据库。

API 采用非 root、只读根文件系统、两个 worker、受限临时空间。PostgreSQL 不映射宿主端口；代理仅绑定回环。内部网络禁止默认外联。短信、微信兑换、旧密码兼容和通知均关闭。合成账户由受控 CLI 准备，JWT 仅在进程内使用，不新增 seed 或调试 HTTP 路由。

API 和 PostgreSQL 仅加入 internal 网络；Nginx 同时加入专属 edge 桥接网络，使 Docker 可以实际发布回环端口。宿主 IPv4 转发与 Docker 防火墙管理继续关闭，不修改现有主机路由转发策略。不要把配置中的 ports 字段视为已验证监听，必须实际请求回环地址。

```powershell
python scripts/staging/backup.py backup --namespace <namespace> --confirm-owned-namespace <namespace>
python scripts/staging/backup.py restore-check --namespace <namespace> --confirm-owned-namespace <namespace> --manifest <本运行的备份清单>
python scripts/staging/local_tls.py --namespace <namespace> --confirm-owned-namespace <namespace>
```

恢复只创建全新的 scratch 数据库，校验后清理该 scratch，绝不覆盖应用库。local_tls 只生成两天有效的 localhost/内部代理开发证书及 Compose override；需显式应用并用提供的 CA 文件验证。它不会申请公网证书、修改 DNS 或安装系统信任。

`down` 实际执行 stop，保留卷。此轮没有授权销毁持久环境，因此不提供自动 down -v。只有明确确认资源归属并取得销毁请求后，才能另行评审删除卷。

服务器操作专用的静态 Docker 在 `/opt/lensflow-staging-s1-20261024`，有独立 socket/data/exec/PID/config；不安装系统 Docker 服务，不改现有 Nginx、80/443、防火墙、DNS 或现有业务库。使用时设置该目录内的 PATH、DOCKER_HOST 和 DOCKER_CONFIG。守护进程没有公网监听。服务器资源有限，测试并发保持有界。

公网 HTTPS 必须另行提供测试域名、DNS 控制权、证书方案、允许网络范围和数据/密钥保管要求。微信合法 request 域名、AppID 主体权限、审核协议和真机验收均是独立门禁。不能仅更新客户端 apiBaseUrl 就绕过私有媒体平台验收清单。
