# Cloud Release — 微信真机受限续窗 01

状态：本地准备，`REMOTE_DEPLOYMENT_AUTHORIZATION_REQUIRED`。用户已确认可用此前绑定的同一手机微信扫码，且手机号快速验证至少剩余 1 次免费额度；该确认不等于远端变更批准。本文件和 `wechat-window-01/plan.json` 封存后，须获得一次新的精确批准；所有旧 SSH 和认证窗口均不复用。

## 目的与执行边界

验证当前正式 API 中既有 User 5 的微信客户身份投影、原生手机号授权及其有权访问的客户业务。该账号的 Web 平台管理员身份保持不变。微信会话必须是 customer/client 权限，不能获取平台或企业管理员权限。本轮不创建账号、绑定另一个微信主体、预约、订单、成品或 MediaGrant，不发送短信。

微信开发者工具仅通过官方 CLI 生成本地预览码；由用户本人在手机微信扫码，主动执行 `wx.login` / `getPhoneNumber` 原生授权。预览不会上传为审核版或发布小程序。Mock、开发工具模拟回调、历史截图均不算真机验收。拒绝授权不应触发手机号交换；发生失败或结果未知时不自动重试。

## 固定目标

- SSH：`root@8.138.5.87:22`；主机 `iZ7xvc6kgcbss4vkj304raZ`。
- ED25519：`SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，认证前严格匹配。
- Engine：`12711407-d20e-43a0-817e-81d4f2a255e7`；仅 `/run/docker.sock`。
- Compose Project：`lensflow_s1_de6826c95049bd23`；现有根 `/opt/lensflow-staging-v3`。
- 现有 API 容器：`71d24a2bd1af68c96678ab931060419e85d1d23a9a93de5b311dae6835bc6757`。
- API 镜像：`sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`。
- API Source：`0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93`。
- PG、proxy 容器与镜像、保护服务、监听端口、原六层 Compose 的具体 SHA 使用已成功 `forward-02` 收据，封存计划列出其全部值。
- 第七层 `/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-5d741b05/compose.cloud-auth-5d741b0580506080.json`，SHA256 `d70ce4e818ec267be89d6b3af8dba9429633e4ebbf3fb89cd076ff0bbaab50d8`。
- PG revision 必须仍为 `f3c4a7b9d10e`；本轮只读查询，不迁移。
- 公网 `https://lensflow.icu`、回环 `http://127.0.0.1:47115`。不改变入口、域名或路由配置。

这些是最近一次真实部署收据，不代表现在未发生变化；执行时必须重新核对。任何冲突、未知容器、未知配置或服务异常均在写入前停止。

## 连接与授权窗口

最多 **1 次新 SSH、1 次密码认证、1 个执行 channel**；客户端 900 秒、远端 600 秒（主流程 540 秒，预留至多 55 秒核验并停止唯一的新 API 候选），绝不自动重连。密码仅本机终端无回显录入，不进入参数、环境变量、文件或证据。

新的授权使用批准后的绝对 UTC 起止时间，最长 4 小时。认证窗口和 SSH 执行均不得超出该截止时间；若到执行时剩余不足 915 秒，停止，不隐式延期。SSH 关闭后真机操作继续受同一截止时间、白名单和数据库累计限额约束。到期自动拒绝供应商认证；已有正常密码登录、`/auth/me`、注销和业务权限逻辑保持原样。不会自动恢复短信额度或另开窗口。

## 唯一允许的配置差异

新增目录 `/opt/lensflow-staging-v3/releases/cloud-wechat-window-01`（0700）；新增第八层 `compose.wechat-window.json`（0600），只调整 API 的四个环境字段：

1. `STAGING_AUTH_PILOT_STARTED_AT`：本次批准后的绝对 UTC 开始。
2. `STAGING_AUTH_PILOT_EXPIRES_AT`：开始后不超过 4 小时。
3. `STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT`：由 0 调整为累计 1。
4. `STAGING_AUTH_PILOT_SMS_LIMIT`：由原累计上限 5 **降低到本次读取的现有累计 used**（必须为 1～5），使短信剩余额度为 0。

第四项不增加额度、不清零，不更换试点 ID，也不改 SMS Enabled、AccessKey、模板或签名。不能单独将 `SMS_ENABLED` 设 false 而保留已配置密钥，现有 Staging 校验会拒绝该组合。

保留 `cloudrelease-5d741b0580506080` 试点 ID、微信身份累计上限 20、三手机号白名单、已批准微信主体白名单、AppID、AppSecret、JWT 密钥、SMS/WeChat Pepper、原七层 Compose、`.env`、所有镜像、PG 卷及媒体。完整 Compose 在内存做仅四字段精确比较；不得打印或持久化展开配置。密钥和白名单正文不出服务器。

## 累计限额与零短信保证

读取同一 pilotID 的 SMS、微信身份请求、微信手机号交换三个现有 HMAC 桶，只输出是否存在、累计 used 和保留期，不输出桶 key、手机号或 OpenID。Cloud 计数桶应保留到 9999 年，正常过期清理不会退款。

写入前要求旧窗口已关闭，SMS 桶存在、`1 ≤ used ≤ 5`，微信身份累计 `used < 20`，微信手机号累计 `used = 0`，查询成功且所有已存在桶保留期覆盖新窗口。SMS 缺桶、非法计数、过期桶、查询失败、Pepper/试点/白名单不一致均停止；不得当作零用量处理。微信桶尚未建立可以在明确的旧上限与旧配置核对下记为未使用。

新 SMS 上限等于当前已消费数，现有原子 `count < limit` 更新不会再预留短信槽位。读取后、切换前以及切换后重新核对计数，不允许下降或不明变化。微信手机号调用也会占用微信身份请求额度，供应商失败不退款。最多 1 次手机号交换，原身份累计 20 不重置，耗尽则停止。

## 门禁、写入与止损

1. 核对主机、Engine、当前三个健康容器及归属/镜像、原服务属性/监听端口、LensFlow 站点配置 SHA、原七层 SHA、当前 API source、资源（可用 RAM 至少 2 GiB、根目录可用盘至少 10 GiB）。仅允许本项目 Compose 展开配置在服务器进程内比较；不得导出 Env、读取日志、其他项目内容、真实业务行或卷内容。
2. 一次只读 PG revision 与三个试点额度读取。不备份/迁移/恢复/建号，不改用户或身份表。
3. 门禁通过才以 exclusive create 新建本轮目录、delta 和脱敏回执。原文件不覆盖。
4. 完整 Compose 在内存核对四字段差异。允许一个现有同镜像的短暂配置校验容器：`--network none`、只读 rootfs、256 MiB、0.5 CPU、32 PIDs、固定本轮 nonce 标签，禁止应用 lifespan、数据库及供应商访问。其 0600 临时 env 文件只在服务器私密目录内使用并按 inode 清理；只清理本轮可确认归属的短暂校验资源。
5. 使用原 Project/原七层加本轮第八层，`up -d --no-deps --pull never api`，仅重建同镜像 API。PG、proxy 容器、卷、网络、资源限制、权限和端口不变。API 会有短暂重建中断。
6. 允许本 Project proxy 执行一次 `nginx -t` 和一次 `nginx -s reload` 更新上游；不重启 proxy，不操作宿主 Nginx。API 短暂重建期间仅允许 proxy 的依赖健康状态变化，最终仍须真实 healthy。
7. 通过有限 HTTPS/回环 `/health`、`/ready`、匿名 `/api/v1/auth/me` 及公开公司目录检查，验证最终容器/配置/原服务与累计计数。操作程序本身不调用微信或短信。
8. 切换后失败，仅在镜像/owner/project/第八层 lineage 均一致时可以停止本轮新 API；保留目录、卷和证据，不删除未知资源、不回滚旧 Auth、不自动恢复活库、不再次连接。结果明确标记失败/未验证。

## 真机步骤与证据

续窗成功后才生成新的官方预览码，用户扫码。先做既有微信身份恢复，检查客户工作区和自身预约；然后由用户主动授权一次手机号，确认仍为同一客户身份。检查拒绝授权、退出/恢复和未授权 B 端访问，按真实客户端可观察能力记录；不能为凑验收次数创建或分配业务数据。

截图不包含 OTP、一次性 code、Token、AppSecret 或完整手机号。真实手机、开发工具、Mock 证据分别标记。没有执行的业务详情、照片/交付权限或平台行为一律 `NOT_VERIFIED`。此次不包含小程序正式上传/审核/发布。

## 明确排除

不重新构建/导入镜像，不修改前端、首页粒子或设计系统，不重复迁移，不创建/提权账号，不改 Booking/CAS/Delivery/MediaGrant，不操作 HarmonyOS，不改其他项目/域名、宿主 MySQL/邮件/Nginx/Docker 服务、CDN、DNS、安全组或云资源。旧授权、旧失败证据、旧归档和旧备份完整保留。
