# LensFlow 持续开放认证交接

更新日期：2026-11-13，Asia/Shanghai。

## 用户决定与范围

所有有效中国大陆+86用户可进行短信注册/登录及微信原生授权；用户明确要求不设置费用型全站每日上限。保留原有手机号、IP、设备、账号、重发冷却和全站分钟等反滥用限制。新模式没有4小时运行期限；发布操作仍使用单次、短时、准确授权。

新增独立默认关闭的 `AUTH_CONTINUOUS_*` 策略，继续 `staging/auth-m2-r1` 的owner、独立PG、存储、来源绑定和外部渠道保护。旧试点代码、计数桶和历史证据不删除、不退款。注册角色、公司审批、成员权限、预约资格和JWT撤销保持原规则。仅现有UID5有显式管理员短信准入；其微信客户投影仍是客户权限。

## 已完成的本地工作

- 应用改动8个文件：core下auth_continuous（新增）、auth_pilot、auth_staging、config、staging；services下sms_recipient、sms_auth、wechat_auth。已与实际部署source manifest逐文件比较，没有其他应用文件变更。
- policy105、services31、原SMS/WeChat/pilot/cloud172、原Staging/统一认证/双身份/初始设密/邮箱137：共445个隔离业务测试通过。
- 最终增量发布工具148个本地边界测试通过（含02跨平台路径回归）；所有相关Python文件Ruff通过。
- 测试使用conftest创建并校验的临时SQLite/媒体和合成provider。没有真实发信、微信交换、开发库/媒体操作。Windows普通沙箱TestClient曾在socketpair创建处中断，未计为通过；最终相关集成测试在已授权的本机回环能力下完整通过，未放松fixture。
- 没有新增依赖、数据库表或迁移，没有修改Web/微信客户端/HarmonyOS、首页粒子或全局设计系统。

## 封存发布

- source：`5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673`。
- release：`ab26c3ffa8f14a566fdb3b7d16777dfcd788693a9a174cb77a0d55f965f15a83`。
- context：`b970dea55e1494d40150fa7f0626da0655b9320543a42bec14e5a3e8882cf2fe`，1,013,760字节。
- 当前API基底：`sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`。只在此基底构建应用层，不安装或升级依赖，不重建PG/proxy/S1。
- 实际成功的02 plan：`7bf3d510235a82dc2cdabf179198817f41a800c1ecda9dd322d9b3f338a37a7a`。
- 实际目录：`/opt/lensflow-staging-v3/releases/cloud-continuous-5caeea6145d2-03708145`。
- 01原plan `ffb5eef2feef66226894a811c5d15272c09311c1e27f9a9a65aaba10142a4191` 在纯校验处停止，未创建其拟用目录。原因是Windows生产器生成两条反斜杠Linux路径；01原工具、plan/grant/收据/frozen完整保留。
- 02使用独立工具和新授权，路径来自已成功Linux收据与POSIX literal。prepare/load会先执行真实接收端纯路径及完整计划校验。原坏计划回归和Windows/POSIX投影均已验证。
- 本地445业务证据：[01 local-validation](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-01/local-validation.json)。02修正/148工具验证：[02 local-validation](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/local-validation.json)。

## 当前发布状态

`CODE_COMPLETE`、`TEST_VERIFIED`、`API_CONTEXT_VERIFIED`、**`DEPLOYED / CONTINUOUS_AUTH_API_DEPLOYED`**。

02在2026-11-13T10:11:59.890280Z（北京时间18:11:59）实际完成并关闭唯一SSH。新ImageID：`sha256:bec45d3a4bdfa770cc55be324b41d8e87d27143d894f318d178731a39c60e4c8`；新API容器：`ee60d9bbe999b2df59b14716b0880656497c805bfc80d59174bd3a0f62bfb530`。源码/runtime、前后Python依赖集合、持续模式运行配置和原配置/服务全部验证通过。

回执明确记录 `audience=public-cn`、`dailyBudget=unlimited`、`continuousRuntimeExpiresAt=null`。原15:29:39试点期限不再控制持续模式；部署授权22:10:05截止仅约束本轮执行，不是应用认证到期时间。实际回执见[02 result.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/result.json)。

API、PG、proxy均running/healthy，OOM=false、RestartCount=0；PG/proxy原容器和镜像保持，PG revision仍为f3。API资源限制768MiB/1CPU/96PIDs，PG512MiB/0.5CPU/96PIDs，proxy64MiB/0.25CPU/48PIDs，均为保留的限制值，不是实测当前CPU/RAM用量。原8层、密钥、卷、媒体、站点和监听边界检查通过。操作程序provider调用、数据库写入、账号写入、迁移均为0。

## 操作与后续

已按[APPROVAL_REQUEST_02.md](C:/Users/Chase/Desktop/LensFlow/deploy/auth-continuous/APPROVAL_REQUEST_02.md)完成门禁、私有配置备份、SHA校验、同基底离线构建、source/runtime/依赖核验、API替换、本Project代理一次检查/reload和最终容器/原服务/HTTP复验。没有迁移、账号写入、付费provider调用或业务造数。01/02连接预算均已消耗，不自动再连。

本人已在原试点截止后，通过“退出本次会话→微信登录/恢复身份”确认“微信恢复正常，原客户业务可见”，对应新source的真实手机人工验收。证据：[post-deployment-wechat.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/post-deployment-wechat.json)。这验证了持续配置发布后的微信身份恢复，不再需要续开旧认证窗口。

本轮未再次实发收费短信或重复手机号交换，不把旧source的手机号真机验收冒充新source重测。没有提取OTP、code、Token或原始HTTP响应，也未独立采集运行时UID。跨账号/管理员接口负向HTTP、同枚旧Token重放401及正式选片交付继续分别记录未验证。小程序隐私文案、平台审核和正式发布不属于本次认证配置发布，仍单独处理。
