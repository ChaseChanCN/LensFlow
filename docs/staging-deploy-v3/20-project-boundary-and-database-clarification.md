# LensFlow项目边界与数据库账号澄清

2026-10-31。以下用户说明是新的范围依据，不回填或覆盖已经执行的SSH原始证据。

## 用户确认

- LensFlow域名为 `lensflow.icu`。
- HTTPS由已有CDN提供。该信息由用户确认，尚不是本轮技术核验CDN配置/证书/回源成功的证明。
- 其他域名属于其他项目，禁止修改其任何内容。后续不再对这些域名进行TLS修复、配置重写、证书续签或数据库账号操作。
- 用户忘记MySQL健康账号，提出尝试新建账号。当前没有已认证的MySQL管理会话；未执行CREATE USER、密码重置或任何MySQL写入。

## 实际数据库依赖

`backend/app/core/config.py::Settings.db_type`仅支持sqlite/postgresql；`sync_database_url/_pg_url`生成PostgreSQL psycopg2连接，`database.py`使用该URL。V3 Compose显式 `DB_TYPE=postgresql`、`DB_PG_HOST=db`、5432。没有MySQL驱动或产品连接逻辑。

`deploy/staging-v2/init-db.sh`已经实现独占PG初始化：在本轮全新PG容器/卷中创建namespace_app角色（NOSUPERUSER/NOCREATEDB/NOCREATEROLE/NOREPLICATION）及其拥有的UTF8数据库，写owner marker并撤销PUBLIC数据库权限。namespace_admin仅为该新PG容器的初始化管理角色。它们不连接或复用宿主MySQL。

MySQL探针存在于部署保护工具，目的仅是观察共享宿主已有服务，不是LensFlow业务依赖。缺少共享MySQL账号不能被改写成LensFlow需要迁移到MySQL或必须重置原账号。

## 新MySQL账号请求的实际阻断

创建MySQL用户需要已有、认证成功且有创建用户权限的管理会话。SSH root身份不等同MySQL管理员认证，已有一次root无密码socket尝试已明确1045拒绝。新建账号不能绕过这一步。[MySQL CREATE USER官方权限说明](https://dev.mysql.com/doc/refman/8.4/en/create-user.html)

因此没有盲目执行CREATE USER，没有读取默认凭据文件、尝试密码、重置root、启用skip-grant-tables、重启MySQL或影响其他项目。请求状态是**管理员认证前置条件未具备，未执行**，不能声称创建成功。

用户已明确答复“按独立 PostgreSQL 继续（推荐）”，引用 `current-chat:user-reply:call_0a09b47f895f468ab3ea6ff787215616:question0`。据此继续现有LensFlow独立PG方案；共享MySQL成功SELECT检查如实保留NOT_VERIFIED，不创建共享MySQL账号。该选择不等于最终H远端部署批准；具体写入对象、SSH预算及止损见[08](08-remote-deployment-approval.md)，须单独明确批准。

## lensflow.icu的只读公网尝试

本机于2026-10-31 01:49:40 UTC（09:49:40北京时间）对lensflow.icu做了一次标准TLS连接准备HEAD，不带凭据、不跟随跳转、不改DNS。系统解析为198.18.0.11，TLS主机名验证错误62，HEAD未发送。证据 `evidence/lensflow-public-cdn-head-01.json`。

该地址属于IANA登记的198.18.0.0/15 Benchmarking特殊用途网段、并非全球可达地址。因此此本机结果不足以确认真实公网CDN解析或证书；不能断言CDN故障，也不能静默把失败标通过。[IANA IPv4特殊用途地址登记](https://www.iana.org/assignments/iana-ipv4-special-registry/)

独立网页读取工具也未能访问该URL；这不提供错误根因或可用性结论。没有关闭证书验证、修改系统解析/代理、绕过浏览器安全提示或接管CDN。CDN供应商、源站地址、回源协议与源站SNI仍未核验。本轮仍只准备回环Staging，不修改公网入口。

## 准备工作继续，执行权限不扩张

可继续完成本机无秘密离线发布包、完整SHA与磁盘预算、专属PG与回环入口方案。共享MySQL和其他项目均不作为可写目标。远端实际安装/导入/建库/启动仍须最终准确H范围批准，旧两次只读SSH预算不能复用。

离线候选已实际完成：[21](21-offline-release-candidate.md)，tar共428165120字节、18个普通文件成员，SHA256 `1f32d4eabc1fc2bf3a99e11b2c64d384d620f4ce99f2e9082ab0a64f22d3dbc6`。生成器20项纯安全测试通过、Ruff通过，另有独立进程外层复核。Docker29.9.2与Compose5.6.1仅在本地隔离容器核验版本和解析配置，没有启动候选daemon或远端服务。
