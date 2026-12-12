# V3 安全复核

受限合成登录默认false，固定四个namespace账号、固定普通角色、真实password hash校验、非管理员；JWT有效期封顶绝对UTC期限（最长4小时）。每次合成会话重新核验namespace/owner、PG数据库/角色/owner comment及非superuser。原正常认证未扩大。关闭开关并正常重载配置后旧synthetic token失效。52项新增测试及实际PG四账号HTTP验证均已执行。

本地Secrets运行文件位于 `.agentwork` 专属目录，运行容器environment也持有必要凭据；公开归档、镜像、证据、URL和命令行参数不包含这些秘密。HTTP证据只记录路由、方法、状态、字节与媒体SHA。JWT/MediaGrant仅内存/header使用。图片通过JWT/MediaGrant既有契约，不公开私有目录。

最新镜像源码及53个锁定依赖经容器内容探针核验，UID10001。Compose具独占owner标签、内网PG、有界资源与私有no-store；操作前验证resource owner。未知资源不停止、不删除，不执行prune。

SSH严格绑定原生客户端、已知ED25519、远端主机身份、program/wrapper/scope SHA及一次create-only预算；预检A及后续单独获批的服务诊断均已执行并消耗，连接关闭。远端部署H未批准。诊断只处理公有证书字段、无凭据单次查询及磁盘元数据，没有读取私钥/密码文件、修改原服务或执行扩盘。不能把只读结果当成生产修复或部署许可。

上传连接池修复只在commit及Pydantic复制响应之后释放refresh产生的只读事务，避免BackgroundTasks等待请求占用连接；未扩大pool或放宽权限。修复前单槽测试能复现超时，修复后定向76项和完整SQLite778项通过。

707原文件复核：无丢失，frontend全部不变，只有5个原app文件在本轮发生授权内变化；新增synthetic服务和测试另记录。未触碰客户端仓库、生产数据库或真实客户上传。详见 `evidence/workspace-integrity-after.json`。
