# H01部署初检停止与本地修正

2026-10-31。H01已获用户明确批准并执行一次连接；不是部署完成报告。

## 实际连接结果

- 批准引用：`current-chat:user-reply:call_ea64cabc90a744fe85028943cb0bb1fe:question0`。
- 已批准plan SHA：`83114e84de3623ac79c216a3b2065bc07e6626511da92a55fad9547a15712c3b`。
- 本机start记录07:40:30 UTC（15:40:30北京时间），耗时10.156秒，固定主机指纹及SSH认证均成功。
- `remote-deploy-01/deploy-result.json`：REMOTE_STAGE_REPORTED_FAILURE，远端SAFETY_STOPPED，reason=GUARD_UNIT_FORMAT，cleanup.ownRootCreated=false，connectionClosed=true，无自动重试。
- 原生SSH发送了用于内存执行的封存预检程序和非秘密scope；**没有发出ready握手，因此两个发布归档未发送**。未创建LensFlow根目录，未解包/安装/导入镜像、未创建PG或账号、未启动容器或修改systemd。没有收到运行凭据。
- 一次H01部署连接预算已消耗；观察会话必须在部署成功后才允许，故H01观察阶段不具备执行条件。未挪用该连接重试，未发起其他SSH。

原plan/grant/start/result/两个归档以及08审批文件保持不变，完整保留历史批准与失败证据。后续新连接必须绑定新的准确H批准，不能用旧授权或“继续”自动续连。

## 已确认缺陷与尚未确认的信息

remote_guard.parse_units原先对受保护服务和Docker service/socket/不存在unit共用五字段精确schema，并无条件要求NRestarts。官方接口将NRestarts列在Service类型接口，Unit公共属性与Socket接口不同；systemctl show默认还会省略空属性。因此一个合法的、没有NRestarts的Docker socket/不存在unit块会被旧解析器拒绝。

依据：[systemd255 D-Bus接口](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.systemd1.html)、[systemctl255 show说明](https://www.freedesktop.org/software/systemd/man/255/systemctl.html)。

**当前原始输出未保留，不能断言这次具体是哪一个unit或字段触发拒绝。** 已确认的是解析器错误假设及可本地复现的失败，实际native触发块仍未知。未为查原因再次连接或读取其他配置。

## 最小修正及保护

- 原nginx/MySQL/Postfix/Dovecot/SSH五服务仍要求完整五字段、真实numeric NRestarts；原服务状态、重启计数和前后比较要求不变。
- Docker检查仍要求三个精确ID及四个公共身份/状态字段。NRestarts可缺省；有则校验为数字，缺省不伪造0。
- 空/部分结果、重复键/块、未知字段/ID、非法状态值一律拒绝；初始和运行期都要求三个原全局Docker/containerd unit明确not-found/inactive/dead。已安装、masked、active、deactivating或不一致状态均拒绝。foreign进程/socket独立门禁保留。
- 收集失败使用固定分阶段代码GUARD_PROTECTED_SERVICE_UNIT_FORMAT或GUARD_DOCKER_UNIT_FORMAT，避免再次只知道笼统unit错误，不输出native原文、配置或秘密。
- 后续入口采用独立remote-deploy-02目录和显式--plan-id；旧CMD缺少新ID，在读取新grant前就拒绝，防止旧入口意外消费新预算。

## 实际测试

`python -m pytest scripts/staging_deploy_v3/tests -ra`：**539 passed in8.99s**，日志 `artifacts/staging-deploy-v3/h02-tools-tests.log`。

`python -m ruff check scripts/staging_deploy_v3`：All checks passed，日志 `artifacts/staging-deploy-v3/h02-tools-ruff.log`。

覆盖完整三unit缺省counter、原五服务缺省/非法counter仍拒绝、可选counter非法拒绝、空/部分/重复/未知unit拒绝、foreign资源拒绝、原重启计数变化拒绝，以及旧launcher不能选择后续plan。均是本地纯测试，不冒充真实systemd复验。

产品镜像源码0e7ea60a...、候选tar及已验证PG业务驱动未变；不重复778项产品回归或真实PG建库。ECS独立Engine/systemd/导入/PG/业务/浏览器验收仍NOT_VERIFIED。新H范围另见24；没有新grant时不连接。
