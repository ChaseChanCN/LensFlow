# M2-R1 L3-01：单API升级与专属管理员精确变更申请

状态：PREPARED / REMOTE_WRITE_NOT_AUTHORIZED。账号方案已经确认，以下实际执行权限等待用户批准。批准后在同一窗口内自主执行已列操作，不逐条再次询问。

## 1. 固定身份

- 目标：`root@8.138.5.87:22`；主机名 `iZ7xvc6kgcbss4vkj304raZ`。
- ED25519：`SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，严格校验，禁止更新known_hosts或接受新指纹。
- 系统Engine：`12711407-d20e-43a0-817e-81d4f2a255e7`；Socket固定 `/run/docker.sock`。
- 原项目：`lensflow_s1_de6826c95049bd23`；原Compose `/opt/lensflow-staging-v3/docker-compose.yml`。
- 原Compose SHA：`73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f`，执行前后均应保持；`.env`只由原生Compose消费，不导出内容。
- 数据库：`lensflow_s1_de6826c95049bd23_app`；业务应用角色同名。PG管理角色仅既有 `lensflow_s1_de6826c95049bd23_admin` 用于备份/恢复副本，不创建或修改PG角色。
- 已确认旧API Image ID：`sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840`；Source `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`；旧revision `d0f2a4b6c878`。
- db/api/proxy容器ID以 `docs/handoff/m2-r1-evidence/remote-preflight-01/result.json` 为固定基线，重新查询必须匹配；任何其他归属/身份变化停止，不自动修复。

## 2. 固定发布物

| 项目 | SHA256 / 身份 |
|---|---|
| 新Source | `454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33` |
| API tag | `lensflow-m2-auth:454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33` |
| OCI config digest | `sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2` |
| Desktop image身份 | `sha256:ecc27d98a18957558085e6870a359607c7bf2708d6b2251d6e258f23466a298a`；远端按config/source/rootfs完整映射核验 |
| API Docker归档 | `4b1c6e9dc0831ba5b1f5e321ea4005daf72b390583f82ddc9305a06e6d9574e2`，165,440,000字节 |
| 已封存发布包 | `9faa677bd14ee73dccfedf9a83945c5032a11027480c9f0e8145254d9d708523`，165,529,600字节 |
| API override | `e97d32c4add43efa2b0e551238c2c5a76a6a5d4cd5587b78742183701af27197` |

上传已封存 `lensflow-m2-r1-release.tar` 以及本轮单账号辅助程序、批准申请和绑定清单。不重新构建API，不上传旧PG/Nginx归档。辅助程序字节SHA由本申请旁的 `change-plan.json` 绑定；不得执行未绑定版本。

## 3. 新目录及数据范围

- 仅新建发布目录 `/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-01`；必要时新建其 `releases` 父目录，禁止覆盖已有同名发布目录。
- 该目录保存上传归档、操作辅助程序和有限脱敏回执；私有备份放在目录内 `private-backup`（root0700、文件0600，不下载到公开证据）。保留旧镜像、原Compose、`.env`、全部现有网络/卷和媒体目录。
- 只新增一个临时恢复库：`lf_m2r1_restore_454afae5932b_01`。必须先检查不存在；只在该库恢复备份，核对成功后将其关闭新连接并保留，不自动drop，不与活库交换。
- 现有应用库只执行目标Alembic迁移、一个新管理员INSERT，以及本次登录/注销产生的一条当前Token撤销记录。不修改原有用户或身份绑定，不修改Booking/CAS/Delivery业务数据。
- 专属新管理员：`staging-admin@lensflow.icu`，名称 `LensFlow Staging Administrator`，role=admin、active=true。邮箱已存在则停止；不重置、不提权。独立强随机密码，通过私密stdin使用，禁止复用SSH密码。
- 管理员凭据仅在本机当前Windows用户可读取的私密位置交付；优先当前用户DPAPI加密。位置固定 `%LOCALAPPDATA%\LensFlow\M2-R1\L3-01\admin-credential.dpapi`，不得进入项目/Git/公开日志或聊天。SSH密码只用于认证，不持久化。

## 4. 连接和时间预算

新批准起最长4小时，安装新的绝对UTC起止时间授权，所有旧预算不复用。

- 最多2次新SSH认证连接：第1次仅核对身份/资源并上传（900秒上限）；第2次执行备份、恢复核验、迁移、建号、替换和观察（1800秒上限）。各最多1次密码认证，不自动重连、不为认证失败重试。
- 可以使用用户已提供的SSH凭据自行认证，不要求再次手动输入。工具不可用、凭据失败或预算用尽则停止，不能增加连接或换认证路径绕过门禁。
- 不安装新SSH服务、密钥、不修改sshd，不打开隧道或公网新端口。
- 允许本次API维护窗口最长20分钟。业务写入无法暂停、恢复验证未完成或窗口不足时不迁移。

## 5. 写入前准入与备份

1. 校验主机、Engine、Compose SHA、旧容器ID/owner、旧Image/source/revision；确认目标邮箱未存在（仅布尔值）、卷/网络和监听仍符合归属；不导出完整inspect、Config.Env、.env、Token或客户行。
2. 只读查询当前三服务的挂载/网络/资源/日志上限，必须与原配置一致且受限；proxy只能绑定 `127.0.0.1:47115`，db/api无宿主公开端口。API不超过768MiB/1CPU/96PIDs；PG不超过512MiB/0.5CPU/96PIDs；proxy不超过64MiB/0.25CPU/48PIDs。不修改限制以适应失败。
3. 只读保存固定unit `nginx.service`、`mysqld.service`、`postfix.service`、`dovecot.service`、`ssh.service`、`docker.service`、`containerd.service` 的Load/Active/SubState/MainPID，以及22/25/80/443/143/465/587/993/3306/47115监听快照；不读其他项目文件或日志，不连接宿主MySQL。运行态缺失/异常则停止；postfix既有active/exited wrapper按进程/监听佐证，不能误报停止。
4. 可用RAM至少2GiB；可用盘至少 `2×新归档大小 + 3×当前数据库大小 + 2GiB`，只做当前资源准入，不宣称长期容量。使用前后固定接口 `/health`、`/ready`、匿名 `/api/v1/auth/me` 检查；公网仅访问 `https://lensflow.icu`，不访问其他项目域名、不改CDN。
5. 验证全部上传SHA后，仅导入新API归档并校验Image/config/source/rootfs。写入原有目录或导入PG/Nginx镜像不在范围。
6. 停止且只停止本项目旧api，冻结API写入；db/proxy保持运行。以umask077生成custom-format `pg_dump --no-owner --no-acl`。恢复到上述新恢复库，用只读查询比较revision、每表行数/约束及用户/身份表摘要；输出仅摘要一致布尔值和计数，不输出客户行。
7. 恢复不匹配/备份失败且活库仍d0、未建号时，可仅重启原api并核对旧状态；保留备份/新恢复库和证据。禁止以快照覆盖活库。

## 6. 精确迁移、建号与替换

1. 原Compose加已封存override创建一次性受限api工具容器，保留既有网络/用户/资源限制，不发布服务端口。仅同名非超级用户应用角色，固定Alembic入口和目标；锁等待5秒/语句30秒。禁止调用旧的empty-database专用 `runtime migrate`。
2. 依次运行镜像Source验证、`alembic current`要求d0、`python -m alembic upgrade e1a3b5c7d989`，再核对目标revision及撤销表/index，原用户和身份摘要不变。
3. 只读挂载本轮绑定的 `provision_staging_admin.py`，通过stdin提供独立随机密码与固定邮箱，显式 `M2_R1_ACCOUNT_APPROVED=staging-admin@lensflow.icu`。辅助程序再次校验Source、namespace、应用角色、profile、e1及事务锁后只创建该管理员；成功后用户总数只增加1，既有身份表不变。
4. 按原Project运行 `docker compose --env-file .env -f docker-compose.yml -f <已批准目录>/compose.m2-r1.override.json up -d --no-deps --no-build --pull never api`，不修改原Compose/.env，不替换PG/proxy镜像。
5. 现有Nginx upstream使用静态 `api:8000` 解析；API更换IP可能导致旧worker仍指向旧IP。因此允许对**本项目既有proxy容器**最多执行一次 `nginx -t` 和一次 `nginx -s reload`，仅刷新上游解析，不修改配置、不重建proxy、不重启宿主Nginx或其他网站。测试失败则停止，不反复reload。
6. 新api须healthy、Source匹配、相同卷/网络/边界/限制且OOM=false、RestartCount=0；db/proxy容器ID不变。SMS/WeChat=false、ordinary legacy=false、synthetic=false，JWT/身份Pepper不变。
7. 只对新管理员执行一次login→me→logout→旧Token401，不记录密码/Token；匿名me401。登录成功才算入口通过；不得用仅插入成功代替。此步骤允许写入该测试JWT的撤销记录。
8. 前后原unit/固定监听不退化；观察60秒的容器OOM/RestartCount/CPU/RAM/磁盘及有限health。公网CDN身份不匹配时明确记为未通过，不改路由或证书。成功后允许保留Staging运行，四小时窗口只限制操作权限，不自动停服务。

## 7. 失败止损与回退权限

- 任何未知归属/不匹配/截断/失败停止推进，保留归档/备份/卷/恢复库，不删未知资源。
- 迁移前失败：仅在活库仍d0且没有新账号/撤销时恢复原api运行；不自动恢复数据库。
- 已迁移或已建号：保留e1和备份，必要时仅停止新api；不自动删除管理员，不回填/删除撤销，不做有损降级。
- 尤其在注销验收后，不得回到忽略撤销的旧API；维持关闭Provider的新版，或停止单个api并报告，后续另批向前修复。无权限覆盖活库、全局轮换JWT密钥或撤销其他会话。

## 8. 本轮明确不包含

真实SMS/微信计费或code交换；注册新客户/摄影师；业务夹具；前端部署或改版；PG/Nginx镜像重建；新数据库角色；全局prune/网络/Volume清理；Docker服务生命周期；其他项目、宿主MySQL、邮件配置、生产Nginx、CDN/DNS/安全组。备份/恢复库本身包含现有私有数据，只可私密校验，不作为功能测试样本。

本次825项完整回归、真实PG28项演练和镜像7项smoke是本地验收；新增建号辅助程序有18项隔离专项/注册权限测试通过。该程序远端运行尚为NOT_VERIFIED。批准文件由 `change-plan.json` 的SHA绑定；授权窗口/连接预算另存新grant，不修改历史证据。
