# S1-RD V2 实施入口

当前为已实现、待 Linux 构建器和远端门禁的候选。没有镜像构建/导入/部署成功声明。
唯一构建身份为 `LENSFLOW_SOURCE_MANIFEST_V2`；A/B/C 的旧 SHA 和归档不变。

## 本地构建

在主项目根目录使用 Python 3.12。所有输出创建时必须不存在，工具拒绝覆盖。

```powershell
python -m scripts.staging_v2.build_manifest --output deploy/staging-v2/manifests/source.json
python -m scripts.staging_v2.package_source --manifest deploy/staging-v2/manifests/source.json --output artifacts/staging-v2/source.tar.gz
python -m scripts.staging_v2.package_source --manifest deploy/staging-v2/manifests/source.json --output artifacts/staging-v2/context.tar.gz --with-wheels
```

V2 清单与证据中的实际文件名优先于以上示例。只选 backend/app、alembic、两个后端配置源文件、deploy/staging-v2、scripts/staging_v2；忽略生成清单和 Python 缓存，拒绝其余私密路径和链接。单文件不超过 8 MiB。源码字节不做换行转换。

离线上下文包含已核对的 49 个 Linux amd64 wheel；新增锁文件使用每项 `--hash=sha256:`。安装强制 `--require-hashes --only-binary --no-index`，无联网回退。固定基础镜像 digest 是历史验证输入，本轮尚未验证其当前漏洞状况、可获取性或新配置兼容性。

已有本地 Linux Docker Engine 后执行（不安装软件、不启动 daemon、拒绝 TCP/SSH builder）：

```text
python -m scripts.staging_v2.build_local --docker <现有本地Docker绝对路径> --endpoint <允许的本地socket> --manifest deploy/staging-v2/manifests/source.json --context artifacts/staging-v2/context.tar.gz --output artifacts/staging-v2/build-01
```

该入口验证上下文 → 本地 Linux/amd64 Engine → 无网络依赖安装 → 镜像 source label/config → 无网络非特权短容器复算源码 → 导出 API 镜像与 SHA。没有 RepoDigest 时准确标为 LOCAL_CONFIG_DIGEST_ONLY，不能假称 registry/OCI manifest digest。部署前另需在独立构建器导出、复核两个固定基础镜像和完整包的传输 SHA；本轮没有这些镜像文件。

## 远端阶段（尚未执行）

必须先有新的独立指纹核对、实例/回滚磁盘记录、原业务功能健康、原业务峰值、daemon 开销、导入峰值和至少 15 分钟有界观测。10 秒采样不能替代真实峰值。新源清单或 JSON 中的 `approved` 字段都不能授予操作权限。

Level 3 需逐项批准 `/opt/lensflow-staging-v2/`、新 namespace/owner、准确镜像/归档 SHA、loopback 端口、全新专属 PG role/db/volumes、资源上限、观察窗口、数据/备份保管、仅停止新容器的止损范围。旧 S1 目录/socket/volume 不能复用。安装独立 Docker binary/daemon 也必须包含在准确授权内；不操作系统默认 Socket、daemon、服务、Nginx、防火墙。

通过门禁后的固定操作顺序：

1. 复核批准路径非链接、socket/daemon data-root 和所有对象 owner；确认新目录/卷无旧数据、端口未占用，导入包传输 SHA 一致。
2. 仅导入已批准镜像，核对 API config ID/RepoDigest 与两个基础镜像 digest；不得现场 build/pull/pip/npm。
3. 明确指定独占 Docker binary、`--host unix:///opt/lensflow-staging-v2/docker.sock`、`--env-file`、Compose 路径和 project。命令中的环境文件不回显、不进入证据。
4. `compose up --no-deps --no-build --pull never db`，观察宿主与原业务；失败即停止新步骤。
5. DB uid70、只读 root、cap ALL drop、全新卷的初始化兼容性必须实测；不得放宽为 root 来掩盖失败。校验当前 OID、owner、marker 和空库后才允许 `compose --profile tools run --rm --no-deps migrate`。迁移使用 advisory lock，拒绝任何非空库；已迁移库重试也会拒绝，不能直接借此升级旧库。
6. 迁移容器完全退出后才能启动 API，再验证 `/health` 和 `/ready`，最后启动 loopback proxy。API 与迁移不得并存，否则不是 448 MiB 预算。
7. 每阶段均需真实低频宿主/原业务观察。服务运行/端口监听只证明观察事实，不能标为原业务功能健康。
8. 第一小批只读 auth/me/order/media 安全检查；稳定后才批准一次独占合成业务 workflow（1 张 640×360 JPEG，最多40请求，串行120秒预算）。HTTP fixture 必须由受信 CLI 在已确认的独占数据库内创建，不能加入公开种子接口。新 workflow 不自动创建账户、不连接任何默认 URL、不输出 JWT/MediaGrant。

资源基线：API256 + PG160 + proxy32 =448 MiB cap，CPU0.5/0.5/0.25，pool1+0；各组件禁 swap、restart=no、PID限制、30秒probe、2m×2日志。cap 不是实际占用或资源安全结论。另预留 daemon/内核至少128 MiB、余量至少256 MiB，取运行与镜像导入峰值较大者；不把 swap 计为容量。

## 停止与保全

原业务退化、OOM/Swap活动、CPU/I/O压力、SSH失稳、磁盘不足、哈希/归属异常、非空/未知数据库都停止推进。只有 Level 3 明确批准时才能停止准确的新 db/api/proxy；保存卷与证据。无清理、prune、卷删除、数据库降级、自动整机快照回滚。未授权 DNS、ACME、80/443、公网媒体、真实短信或微信付费兑换。

当前可运行验收：`python -m pytest scripts/staging_v2/tests -q`；FastAPI 隔离 HTTP 测试在 `backend/tests/test_staging_v2_http.py`，使用 SQLite 和临时媒体，不证明 PostgreSQL16、Nginx、服务器、微信真机通过。
