# S1-Deploy-V3：本轮预检与联调授权范围

本文件为待批准的具体范围。旧S1连接授权均不复用。未批准前不建立新SSH连接；远端有状态部署另待最新镜像与资源预检完成后集中批准。

## A. 一次只读预检

- 客户端：Windows原生 `C:\Windows\System32\OpenSSH\ssh.exe`。
- 目标：`root@8.138.5.87:22`。使用已存在known_hosts中ED25519公开记录，严格核验 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。不关闭StrictHostKeyChecking，不更新known_hosts。
- 最多1次连接、1次本机交互式密码输入、1个固定只读程序；不自动重连；远端执行最多120秒，客户端总计180秒。密码由本机终端直接读取，不进入参数、环境、文件或聊天。
- 身份：hostname、UID、OS、CPU架构/数量、boot ID、uptime。身份或指纹不符立即停止。
- 资源：约30秒、7个样本的/proc CPU、MemAvailable、Swap、OOM、CPU/memory/I/O PSI；根盘statvfs/df、inode、必要lsblk元数据。
- 服务：systemctl只读状态与固定进程RSS摘要；监听端口仅端口/地址/进程名，不记录完整进程参数或环境。
- Docker：只读version/info/compose version；默认socket和已识别历史S1 socket的stat元数据及只读资源摘要；不启动daemon、容器、pull、build、导入、prune或更改配置。旧 `/opt/lensflow-staging-s1-20261024`、候选 `/opt/lensflow-staging-v3` 仅存在性、归属、顶层文件名及有限占用元数据，不读.env/secret/客户媒体。
- 原网站：仅从 `/etc/nginx` 或 `/www/server/panel/vhost/nginx` 的受限配置文本提取最多3个具体非通配server_name，不输出原配置；对这些已配置主机名使用本机回环80/443进行一次HTTP/HTTPS HEAD，连接3秒/总5秒，不跟随重定向、不读正文、不关闭TLS校验。仅记录主机名、状态码及TLS成功/失败。若不能确认原站点，功能健康保留未验证。
- MySQL：最多一次本机unix socket连接，使用最小环境、`--no-defaults --no-login-paths`、`MYSQL_TEST_LOGIN_FILE=/dev/null`，不继承MYSQL_PWD等变量，执行 `SELECT 1, VERSION()`；不读取凭据文件、不读业务表、不猜密码、不重试。不支持上述安全选项或认证拒绝时记录未验证，不降级重试、不改认证。
- 邮件：Postfix/Dovecot服务状态、对应25/143/465/587/993监听元数据；最多对回环25和143做无认证banner/连接检查。不发送邮件、不登录邮箱、不读正文/队列内容。
- 日志：最近30分钟的固定系统unit错误/告警计数；不导出原文。日志可读性不足即未验证。
- 停止：主机身份异常、目标服务failed、采样OOM增加、持续严重内存/I/O压力。该连接不进行远端部署或资源清理。

## B. 合成账号的限时登录（另待明确选择）

当前严格staging关闭短信、legacy密码与外部通知；主站现有LoginPage仍是邮箱密码。旧E2E直接签JWT不能当真实登录。本轮不能默默放开所有普通用户登录。

可选的最小兼容方案：新增默认关闭的staging合成登录开关，仅在专属namespace/owner/PG数据库安全校验通过时启用；仅接受该namespace生成的四个合成账号：photographer、client、other-photographer、other-client，固定格式为 `<角色>.<lensflow_s1_随机namespace>@example.com`；只允许现有 `/api/v1/auth/login` 验证数据库中对应哈希密码。禁止公开注册、真实账号、admin、任意allowlist和SMS发信。窗口不超过4小时，过期后拒绝登录，关掉开关可立即撤销。普通用户及管理员原认证流程不变。

仅供独占本地PG验收和经后续远端部署范围批准的回环Staging。前端采用本机同源Vite `/api` 代理至经批准的SSH本地转发，不开启宽泛CORS，不公开API，不改原Nginx或80/443。

如用户选择保持严格禁用，则不添加上述开关；后台业务可用受控操作员令牌验证，但远端普通摄影师真实登录与完整浏览器E2E必须标NOT_VERIFIED。

## C. 后续部署批准

A不授权任何远端部署写入。B不授权连接或部署。完成最新源码快照、镜像身份、独占本地PG16验收和真实主机预检后，另提交一次精确部署目录、socket、namespace、volume、role、端口、字节数、SHA、资源预算、回退及时间窗口，获批后执行该整个窗口，不逐命令重复询问。
