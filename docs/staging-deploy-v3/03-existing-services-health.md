# 03 — 原网站、MySQL、邮件与SSH健康基线

## 结论

原服务有运行迹象，三个原站点的回环HTTP HEAD均200，SMTP/IMAP无认证问候通过。较新诊断已将回环TLS失败定位为hostname mismatch，并确认MySQL在唯一实际socket上响应认证拒绝；**HTTPS有效性、MySQL查询及近期日志门禁仍未通过**，不能合并标成VERIFIED_EXISTING_SERVICES，也不能据此批准部署写入。

进程、监听、HTTP与邮件事实来自2026-10-30 12:24:52 UTC开始的预检；TLS/MySQL细化来自2026-10-30 17:09:41 UTC（北京时间2026-10-31 01:09:41）另一次准确批准的有界诊断。两次连接均已关闭、无自动重试，本文件只是本地复核保存证据，没有再次访问服务器。

| 服务 | unit、进程与监听 | 验证边界 |
|---|---|---|
| Nginx | active/running，6个进程，80/443 | HTTP可读；HTTPS验证未通过 |
| MySQL | mysqld.service active/running，mysqld进程，3306 | 进程存在不等于SQL成功 |
| Postfix | active/exited，master/smtpd进程，25/465/587 | wrapper的exited不能单独当daemon停止；25问候通过 |
| Dovecot | active/running，143/993等监听 | 143问候通过，未验证邮箱登录与投递 |
| SSH | ssh.service active/running，22 | 严格主机密钥核验和认证连接成功并正常结束 |

部分unit MainPID=0，不能覆盖实际进程/监听证据；反过来active也不等于功能完全健康。窗口进程RSS摘要：nginx167,340KiB、mysqld190,236KiB、dovecot4,608KiB、master4,752KiB、sshd29,560KiB，不是峰值。

## 原网站

从受限原配置提取具体server_name，回环80/443各一次HEAD；不读正文、不跟随跳转、不关闭TLS校验。

| host | HTTP | HTTPS |
|---|---:|---|
| api.imaginedragons.net | 200 / exit0 | status0 / curl exit60 |
| danreynolds.cn | 200 / exit0 | status0 / curl exit60 |
| fanpages.cn | 200 / exit0 | status0 / curl exit60 |

以上curl exit60是较早的历史观测；较新诊断以OpenSSL对127.0.0.1:443分别发送上述三个SNI，启用证书链与hostname验证，无bypass，最多3次握手。三次均exit1、verifyErrorCode=62、category=HOSTNAME_MISMATCH，并返回同一公开leaf：

- DNS SAN仅imaginedragons.net，与上述三个请求host均不匹配。
- notBefore=Jun 28 05:38:43 2026 GMT；notAfter=Sep 26 05:38:42 2026 GMT，日期上也早于本次观测时间。
- issuer=C = US, O = Let's Encrypt, CN = YR2。
- SHA256 fingerprint=4D:62:A2:E3:85:20:C1:0C:DB:CA:6C:61:DF:CA:1C:B3:0F:2B:00:A6:86:90:B0:48:09:0B:45:36:53:3D:DC:2F。

实际返回的验证错误为名称不匹配；有效期为公开leaf元数据，不能将它改写成OpenSSL本轮报错码。该证据只说明本机回环443路由为三个SNI呈现同一leaf，**不证明三个公网访问路径/CDN/前置代理均异常**。未使用-k、未改Nginx/CA/证书/DNS，未读取私钥或保存原始握手/证书PEM；未执行修复。

## MySQL

较早预检仅一次无凭据文件本机socket SELECT 1, VERSION()，exit2、version=null，未能细分原因。较新诊断进一步确认：/usr/bin/mysql是MariaDB **10.11.14客户端**，不是已查询到的服务端版本；五个固定候选中唯一存在的实际socket为/tmp/mysql.sock。只在该socket执行一次最小查询尝试，queryExit=1，errorNumber=1045、sqlState=28000、category=AUTHENTICATION_DENIED，无重试。

因此已确认实际socket上的服务响应了认证拒绝；SELECT 1, VERSION()没有执行成功，服务端版本和查询健康仍为NOT_VERIFIED_QUERY_FAILED。不能将拒绝改写为“数据库损坏”，也不能据此修改认证。credentialsRead=false、businessTablesRead=false，最小环境不继承变量，HOME=/nonexistent、MYSQL_TEST_LOGIN_FILE=/dev/null；客户端禁用option files的策略有本地能力证据。没有读取凭据文件、猜密码、访问业务表或保存原始客户端输出。

## 邮件、日志和前后对照

回环25与143均connected=true、expectedGreeting=true，没有认证/发邮件/读取正文或队列内容，也未保存banner原文。只证明基本问候，不代表端到端发信/收信成功。

logs.status=NOT_VERIFIED，不能写“近30分钟无异常”。尚无部署后的功能对照，因为远端部署没有实施；remoteStateWrites=0仅证明本轮没有远端写，不等于所有原业务已做前后完整验收。

当前门禁：原站HTTP及基础邮件问候有界实测成立；回环TLS失败与MySQL认证拒绝已有准确诊断，但HTTPS有效性、MySQL只读查询、近期日志仍未通过完整门禁。未修改原网站Nginx/MySQL/Postfix/Dovecot/SSH，未发送通知或邮件。较新诊断remoteStateWrites=0、remoteDeploymentAuthorized=false；H部署写入仍未批准/执行。

证据：evidence/preflight-result.json的services/processes/listeners/websites/mysql/mail/logs及evidence/service-diagnostics-01/diagnostic-result.json的observations.tls/mysql。批准范围见00-preflight-scope.md、preflight-plan.json及本次有界诊断授权记录。
