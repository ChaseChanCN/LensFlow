# S1-Deploy-V3：原服务定点只读诊断申请（尚未批准）

2026-10-31。此申请与已经完成的预检 A、以及未来远端部署 H 均分离。上次 `preflight-result.json` 已记录一次成功连接；旧预算已消耗，旧grant和旧CMD不得复用。本文件和固定程序仅已准备，未新建SSH连接。

## 原因与已取得证据

保存的预检实测：4 CPU，MemTotal约15070MiB、MemAvailable最低约13806MiB；物理磁盘80GiB，但根分区仍约40GiB、可用约7.49GiB。三个现有域名HTTP均200，HTTPS均curl exit60，MySQL安全探针exit2；默认Docker及历史S1 socket/目录不存在。这些是既有结果，不用本次诊断重复资源压力采样，也不据此执行扩盘或安装。

## 新申请的准确范围

- 目标仍为 `root@8.138.5.87:22`，使用Windows原生OpenSSH，严格匹配ED25519指纹 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。主机需为既有 `iZ7xvc6kgcbss4vkj304raZ`、root UID0、x86_64，身份不符停止。
- 最多**1次新SSH连接、1次本机无回显密码输入、1个固定程序**；不自动重连。客户端总限时120秒、固定远端程序alarm90秒。新grant必须绑定本文件、程序和执行器的实际SHA，使用新的绝对UTC窗口；不接受旧预检grant。
- 固定TLS主机仅：`api.imaginedragons.net`、`danreynolds.cn`、`fanpages.cn`。各最多1次连接服务器本机 `127.0.0.1:443`，SNI和主机名验证均使用对应域名。OpenSSL显式 `-verify_return_error -verify_hostname -verify 6 -CApath /etc/ssl/certs`，不使用 `-k`、不禁用证书链或主机名验证、不发HTTP正文或业务请求。记录数值verify error及错误类别。
- 解析握手已经呈现的**公有leaf证书**日期、issuer、DNS/IP SAN和指纹，不保存PEM。如果严格验证失败，不能为取证新建不校验的会话。
- 当握手没有给出可解析公有leaf时，允许只读扫描 `/etc/nginx`、`/www/server/panel/vhost/nginx` 内至多80个普通配置文件、4MiB总文本，从匹配上述三个server_name的server块提取**仅 `ssl_certificate`** 指令，不提取或读取 `ssl_certificate_key`。每域名最多2个公有证书候选，实际解析后的路径必须位于 `/etc/letsencrypt`、`/etc/ssl/certs` 或 `/www/server/panel/vhost/cert` 内，且是root所有、非组/全局可写的普通 `.pem/.crt/.cer` 文件。拒绝privkey/private/id_rsa/id_ed25519、key.pem与客户端密码文件。只读第一个明确标注的CERTIFICATE块，遇到其他PEM类型拒绝，在END CERTIFICATE边界停止；只投影公有字段，不输出原文。配置文件候选**不能冒充握手已验证的peer证书**。
- MySQL只定位**已安装客户端的二进制元数据、无连接的version/help安全选项、固定Unix socket元数据**。客户端候选仅 `/usr/bin/mysql`、`/usr/local/bin/mysql`、`/www/server/mysql/bin/mysql`、`/usr/bin/mariadb`，要求可执行普通文件、root所有且非组/全局可写；不安装或替换客户端。
- 所有MySQL子进程使用全新最小环境，明确 `HOME=/nonexistent`、`MYSQL_TEST_LOGIN_FILE=/dev/null`；不继承MYSQL_PWD、MYSQL_HOST、MYSQL_HOME等变量。version/help均以 `--no-defaults` 开头，不使用 `--print-defaults`，不读取用户默认凭据。
- 查询前依据**已识别版本和help**选择安全方式：Oracle MySQL5.7/8.0使用官方文档支持的登录文件环境重定向和 `--no-defaults`；Oracle MySQL8.2+仅当help明确列出 `--no-login-paths` 时才加该选项；明确MariaDB客户端使用其文档的 `--no-defaults`。无法识别、缺少必要安全选项即停止SQL，不盲删flag或执行失败后降级重试。
- Socket候选仅 `/run/mysqld/mysqld.sock`、`/var/run/mysqld/mysqld.sock`、`/tmp/mysql.sock`、`/www/server/mysql/mysql.sock`、`/www/server/data/mysql.sock`。必须由只读 `ss -H -xlnp` 证明属于mysqld/mariadbd的监听socket，且去重后只有一个实际socket，才显式 `--protocol=socket --socket=… --user=root`，最多一次 `SELECT 1, VERSION()`。不猜密码、不提示输入MySQL密码、不读取凭据文件或业务表，不改认证。拒绝或错误只输出错误编号、SQLSTATE及类别，禁止原始stderr。
- 根盘仅 `statvfs('/')`、`lsblk`必要结构元数据、`df -P -B1 /`、`df -Pi /`。`growpart`、`resize2fs`仅查询存在性和文件元数据，**不调用它们，连 --help/--version也不执行**。不修改分区、文件系统、挂载或云盘。
- 不查询Docker资源，不启动/安装Docker，不修改Nginx/MySQL/邮件/SSH服务，不读邮件，不上传、不部署、不进行公网API开放、DNS、证书续签或云操作。

## MySQL兼容性依据

`--no-login-paths` 是MySQL8.2.0新增，并非旧客户端普遍存在；不能把先前exit2直接认定为MySQL服务损坏。[Oracle MySQL官方说明](https://blogs.oracle.com/mysql/--no-login-paths)

MySQL5.7/8.0的 `--no-defaults` 仍有登录文件例外，官方说明可用 `MYSQL_TEST_LOGIN_FILE` 指定另一登录文件。因此本次的版本分支是在**查询之前**基于文档选择，环境重定向始终存在，不能在失败后改回读取root凭据。[MySQL5.7选项处理](https://docs.oracle.com/cd/E17952_01/mysql-5.7-en/option-file-options.html)、[MySQL8.0选项处理](https://docs.oracle.com/cd/E17952_01/mysql-8.0-en/option-file-options.html)

MariaDB文档规定 `--no-defaults` 必须位于首参数位置，并关闭选项文件读取；本次也保留相同的无凭据环境。[MariaDB选项文件说明](https://mariadb.com/docs/server/server-management/install-and-upgrade-mariadb/configuring-mariadb/configuring-mariadb-with-option-files)

## 待批准后的执行方式

使用单独的新OUT `docs/staging-deploy-v3/evidence/service-diagnostics-01`、plan、grant和create-only连接预算。已准备独立的 `native_diagnostic.py` 和 `run-approved-diagnostic.cmd`；新CMD只有在root按新用户批准写入专属grant及对应批准引用文件后才可运行，缺任一文件立即拒绝，不在窗口自动询问批准或自行授权。用户亲自打开本机终端并直接向原生SSH输入一次密码。不调用或模拟UI工具绕过Terminal限制，不自动弹出不可交互窗口，不复用 `run-approved-preflight.cmd`。

固定程序、独立执行器、手动入口和本机安全测试均已准备；仍然没有创建本次实际plan/grant、没有建立新连接。执行器/入口经root审阅且新范围获批后，才可执行；旧grant及已消耗的预检预算不因新工具存在而恢复。
