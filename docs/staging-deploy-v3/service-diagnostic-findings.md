# 原服务定点诊断结果与最短澄清路径

本报告仅在本机读取已经保存的结果与历史文本材料，没有建立新连接、再次授权、生成新探针或修改诊断工具。本次诊断连接已经消耗完毕，不能重用其grant或CMD。

## 结论

1. **磁盘容量的新实测成立**：当前根文件系统可用47,930,671,104 bytes，即 **44.64GiB**。它与早先7.49GiB可用容量的观测不同；不能继续使用旧磁盘余量代表当前状态。两次观测之间根分区与文件系统可见容量增加，实施者、方法、准确变更时间均未由本次证据确认。本工具没有执行扩盘。
2. **TLS仅能判定本机回环入口的失败**：三个指定SNI连接的目标均为 `127.0.0.1:443`，均得到同一leaf，SAN仅含 `imaginedragons.net`，数值验证错误为62／HOSTNAME_MISMATCH。该证书notAfter为2026-09-26 05:38:42 UTC，按本次观测UTC时间已经过期；这是证书日期的独立比较，不能把实际返回的62错误改写为10。没有验证公网DNS、CDN、IPv6或公网入口，**不能据此断言三个公网网站均异常**。
3. **MySQL认证层有响应，但SQL健康仍未验证**：被识别为MariaDB10.11.14的是客户端，不是已确认的服务端版本。唯一已识别MySQL监听socket `/tmp/mysql.sock` 回应1045／28000认证拒绝，不能写为数据库宕机；认证未成功，也不能写为 `SELECT 1, VERSION()` 已成功执行。
4. **现有本地材料不足以认定TLS根因**：已经能确认探针名来自配置候选采样，而非经负责人确认的活动HTTPS站点清单；但没有原生产443 vhost的完整有效配置投影，不能确定某域名误选、命中默认虚拟主机，或公网与回环入口不同。无需再SSH即可先澄清站点身份；要最终验证实际入口，仍取决于负责人能够提供的已有资料，不能保证仅凭当前文件补齐所有健康门禁。

## 证据身份与时间

- 新结果：[diagnostic-result.json](evidence/service-diagnostics-01/diagnostic-result.json)，原生SSH exit0、host key匹配、已认证、连接关闭，无自动重试。客户端约8.938秒，固定远端程序约0.238秒。
- 远端观测时间：`2026-10-30T17:09:41.086380+00:00`，即 **2026-10-31 01:09:41（Asia/Shanghai）**。这是保存的观测，不是撰写本报告时再测。
- 结果顶层 `VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION` 仅说明本次连接与结果框架成立；`VERIFIED_BOUNDED_DIAGNOSTIC_EXECUTION` 仅说明固定程序执行完成，不等于网站及数据库全部健康。
- 结果文件SHA256：`2f68fa06ef431b26ffa3f996297b1996cb70821805468dae6bb0e1f331d1aee4`。
- 旧预检：[preflight-result.json](evidence/preflight-result.json)，其连接开始于2026-10-30 12:24:52 UTC；SHA256为 `59caa05b3153351010d0f074f63dd2d66756e2c0ce31bece5fce812f7acba508`。本报告没有覆盖、修正或回填旧结果。

## 磁盘：新的容量输入

| 项目 | 早先预检 | 本次定点诊断 |
|---|---:|---:|
| 物理vda | 85,899,345,920 bytes / 80GiB | 85,899,345,920 bytes / 80GiB |
| 根分区vda3 | 42,737,843,712 bytes / 约39.80GiB | 85,687,516,672 bytes / 约79.80GiB |
| statvfs根文件系统容量 | 41,882,943,488 bytes / 39.01GiB | 84,151,820,288 bytes / 78.37GiB |
| 非特权可用容量 | 8,037,593,088 bytes / 7.49GiB | 47,930,671,104 bytes / **44.64GiB** |
| 根文件系统inode | 2,608,144 total / 2,176,652 available | 5,224,464 total / 4,792,568 available |

本次df显示根文件系统容量使用率41%、inode使用率9%。物理盘、分区及文件系统可见容量是不同指标，不能将78.37GiB文件系统或79.80GiB分区误写成物理盘不足80GiB。

两份结果记录了相同hostname和boot ID，仅可用于对照。`disk.resizeCommandsExecuted=false`，growpart及resize2fs各自 `executed=false`；只检查了存在性及元数据。因此不声称“Agent已完成扩盘”，也不猜测是用户、系统或其他程序实施。

当前镜像上传／导入磁盘预算应使用新的44.64GiB可用值重新核算。该值本身不是最终部署容量批准，也不替代新镜像大小、导入临时空间、PG、媒体、日志及原服务冗余预算。

## TLS：实际验证失败与边界

| SNI／待验证主机名 | 实际连接地址 | 退出／验证码 | 公有leaf SAN |
|---|---|---|---|
| api.imaginedragons.net | 127.0.0.1:443 | exit1 / 62 | imaginedragons.net |
| danreynolds.cn | 127.0.0.1:443 | exit1 / 62 | imaginedragons.net |
| fanpages.cn | 127.0.0.1:443 | exit1 / 62 | imaginedragons.net |

三次leaf SHA256指纹相同：

`4D:62:A2:E3:85:20:C1:0C:DB:CA:6C:61:DF:CA:1C:B3:0F:2B:00:A6:86:90:B0:48:09:0B:45:36:53:3D:DC:2F`

Issuer为 `C = US, O = Let's Encrypt, CN = YR2`；notBefore为2026-06-28 05:38:43 UTC，notAfter为2026-09-26 05:38:42 UTC。本次确实解析到了握手提供的公有leaf，`publicLeafParsed=true`，没有使用配置公有文件fallback；未保存PEM或读取私钥。证书链与主机名验证均开启，`verificationBypass=false`。

可确认：这些SNI在本次回环TLS入口上没有得到名称匹配的leaf，且该leaf日期按采样时钟已过期。不可确认：公网真实证书、DNS指向、CDN终止、IPv6入口、公众浏览器结果，或者原服务全部不可用。

旧预检曾记录 `0.0.0.0:443` 的nginx监听；不能据此声称当时存在某特定IPv4地址独占443，也不能把相隔约4小时45分钟的监听元数据当成本次诊断同时刻的完整有效配置。它没有提供公网路由、IPv6、前置代理或各HTTPS虚拟主机映射。

## 本地材料能否确定“选错域名／监听地址不同”

已审阅旧S1／SSH／recovery／rollback／host-capacity／Deploy-V2目录中选定的本地Markdown、Python、JSON、conf、yml文本、相关脚本和部署配置；本轮搜索四个域名无匹配。此负向结果不是对全部归档或本机文件的穷尽证明。

已核对的主要 `nginx.conf` 及冻结交付副本是LensFlow Staging代理，内容为 `listen 8080 default_server; server_name _;`。另有 `deploy/staging/nginx.tls.conf.example` 使用8443和占位域名 `staging.example.invalid`；本地TLS脚本把该模板改成localhost/proxy。它们都不是原生产站点443配置，不能拿来解释三个站点的TLS选择。

依据 [preflight_program.py::website_names](../../scripts/staging_deploy_v3/preflight_program.py)，域名采样是：受限目录中的server_name词项去重、排序，最多取前三个；没有要求同一server块配置443／ssl，也没有核验该文件属于正在加载的include链。由此能确认它们是**配置候选域名**，不能直接提升为“已由业务负责人确认必须保护的三个活动HTTPS站点”。HTTP HEAD 200也没有记录虚拟主机身份或页面内容，不能反向证明HTTPS配置存在。

这说明候选集代表性需要澄清，但**不证明某一个具体域名一定误选**。新结果同样不能区分默认虚拟主机、共享证书配置、尚未加载的配置与不同公网终止入口。本报告不选择或编造根因。

## MySQL：从不透明exit2缩小到明确认证拒绝

- 客户端路径 `/usr/bin/mysql`，识别vendor=MariaDB、version=10.11.14；这是客户端身份。`serverVersion`不存在，因为VERSION查询没有成功。
- help显示支持no-defaults，不支持no-login-paths；使用 `MARIADB_DOCUMENTED_NO_OPTION_FILES` 策略。最小环境 `HOME=/nonexistent`、`MYSQL_TEST_LOGIN_FILE=/dev/null`，不继承认证变量，不读默认凭据文件。
- `ss`投影找到唯一MySQL监听候选 `/tmp/mysql.sock`，程序显式选择该socket；只尝试1次，未重试。
- `queryExit=1`，`errorNumber=1045`、`sqlState=28000`、`category=AUTHENTICATION_DENIED`。这支持“socket端认证层有答复”，不支持“数据库宕机”，也不支持“SQL成功、业务表完整、备份可恢复”。
- 旧预检exit2没有详细分类；本次结果不能倒推旧exit2一定就是哪个原因。现在已取得的客户端身份只应解释本次安全策略选择。
- 保留 `NOT_VERIFIED_QUERY_FAILED`／SQL健康未验证。不能为了补齐门禁去读取root密码配置、猜密码、降低认证、使用本地S1 PostgreSQL凭据尝试原MySQL，或再次自动连接。

## 最短后续澄清：先不用新SSH

先向原业务负责人集中取得以下**既有、非敏感资料**，不主动发起新SSH、DNS、HTTPS或SQL探针：

1. 确认目前必须保护的活动域名和实际HTTPS入口：这三个配置候选是否仍在使用、是否要求在该ECS直接提供HTTPS，还是由已有其他入口终止TLS。
2. 如已有配置备份／面板导出／证书清单，提供脱敏的 `listen`、`server_name`、default_server标记及对应公有证书日期、SAN／指纹映射。不要完整Nginx配置、ssl_certificate_key、私钥、密码或Token。现有本地S1 8080代理不能替代这一映射。
3. 如已有近期MySQL只读健康结果或监控记录，提供脱敏时间、SELECT1结果和服务端版本；如没有，交原数据库负责人在其既有受控会话自行检查并提供结果，而不是把密码发给Agent或让本工具再次连接。

这些资料必须标注为负责人提供／已有记录，与Agent已经实测的内容分开。如果负责人能够明确证明候选是停用／HTTP-only或另有真实TLS入口，可以收窄需保护的业务范围；只有声明、没有对应证据时仍不能改写为技术验证通过。若提供的信息不足，保留原服务健康门禁未完成，由root集中说明准确缺口；本报告不再实现another probe或申请连接。

## 本次门禁状态

| 项目 | 当前准确结论 |
|---|---|
| 新SSH诊断执行 | 已成功、已关闭，预算已消耗 |
| 根盘当前可见余量 | 新实测44.64GiB；可用于重新计算磁盘预算 |
| 回环三个SNI的TLS | 名称验证失败；同一leaf日期已过期 |
| 公网原网站HTTPS | NOT_VERIFIED，不能由回环结果代替 |
| MySQL认证层 | socket端返回1045认证拒绝 |
| MySQL SELECT／服务端版本 | NOT_VERIFIED，未取得SQL成功证据 |
| 原服务整体健康 | 尚不能标VERIFIED_EXISTING_SERVICES |
| 远端部署授权 | 本诊断不授予任何部署或维护写入权限 |

证据与源码保持原样：diagnostic程序字符串SHA256仍为 `dcbff35fc477ad8c38b486540ed1b016cdeec0d40be7eaae010761353cd1aa4f`；scope、wrapper及手动入口应继续与已消耗plan的哈希一致。本次仅新增本报告，无需为文档投影重跑后端或执行远端测试。
