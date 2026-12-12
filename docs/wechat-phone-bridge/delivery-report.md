# 微信手机号桥接交付

已在主项目实现原生手机号 code → 微信可信手机号 → 现有 client User/JWT 桥接。默认禁用，真实凭据、平台权限、额度、微信/真机和部署 HTTPS 均 NOT_VERIFIED；没有上线或迁移业务数据库。微信与 HarmonyOS 源码、Git HEAD 和状态均与起始快照一致，见 evidence/protected-workspaces.json。

## 客户端交接

- `POST /api/v1/auth/wechat/phone-login`：独立 phone_code + login_code，200 返回 TokenResponse，202 返回 registration_required / link_required 和短期证明。
- `POST /api/v1/auth/wechat/register`：证明、称呼、明确 accept_terms 和 consent_version，201 返回固定 client 身份。
- `POST /api/v1/auth/wechat/link`：证明 + 旧邮箱密码 + 明确 accept_link，200 保留原 User ID。短信和微信使用同一 PhoneIdentity。
- 成功后仍调用 `/api/v1/auth/me` 核对 id/role/is_active；预约、订单、照片等规则没有改动。

准确 DTO、响应、错误及 retry 语义见 [client-contract.md](client-contract.md)，实际 [OpenAPI](openapi.json) 已生成，200/202 和私密 422 的模型分别描述。配置在 backend/.env.example，真实 .env 未修改。

## 身份边界

不会按旧 User.phone 自动匹配；新用户明确同意后注册。已有 PhoneIdentity 遇到未绑定微信身份，需要独立旧账户证明；纯手机号旧账户没有该证明时要求支持恢复，不接受刚由同号获得的短信 JWT 绕过。号码回收/争议策略及现有短信通道的边界在 [security-and-recovery.md](security-and-recovery.md)。

微信身份是既有 User 的绑定，不是第二套客户。Code/proof 摘要、跨进程占用和限流、一次性确认、数据库唯一约束及短期有效期均已实现。稳定平台 token 在进程内安全缓存，同进程合并刷新，TLS 验证开启，不跟随重定向，不重放未知消费 code。原始 code、session_key、平台 token、密钥不落库；SQL 参数和认证错误脱敏。

## 已执行验证

- 全量后端：**672 passed / 159 skipped / 0 failed**，共 831 项，其中新增桥接 **62** 项。
- 实际 FastAPI TCP HTTP 在临时数据库中验证微信注册/JWT/me、短信复用同一客户、预约 pending、本人列表和他人详情 403；没有真实微信或短信调用。
- 临时 SQLite 迁移升降级、旧 PhoneIdentity 保留、并发单消费/单建号、禁用/角色、回收隔离、确认/重放/超时/应用不匹配、恶意输入和日志脱敏通过。
- 新增认证实现、测试、迁移和证据脚本 Ruff 通过。少量已有文件的旧导入/长行格式诊断未作为业务改动清理。
- PostgreSQL 新迁移离线 DDL 生成通过，**实际 PostgreSQL 执行未验证**；跳过原因按原样保存于 evidence/test-summary.json。

最终 JUnit 在 evidence/full-tests.xml，是按唯一用例名核对的真实执行结果聚合，**不是单次全绿运行声明**；每个用例的来源见 final-test-provenance.json。原始分组输出在 full-shard-0/1/2.log，正确加载 PostgreSQL fixtures 的目录重跑在 postgres-fixtures-rerun.log。首次串行全量有一项测试在收集时生成未来时间，约 14 分钟后执行时已变成合法时间，因而失败；只修复了测试构造时机，产品代码未因此改变，原始失败保留于 full-tests-initial-failure.*。随后分组入口未加载嵌套 PG fixtures，产生 158 项设置错误，原始记录也保留；这部分已用明确 pyproject 配置和目录入口实际重跑，得到正确的跳过结果。临时分组驱动归档为 evidence/parallel-runner-initial.py.txt，不作为正式测试入口交付；标准复验入口仍为 backend 下的 `python -B -m pytest`。所有测试使用主项目 .agentwork 下独占临时目录，已有测试隔离护栏确认业务数据库和上传文件指纹不变，退出清理测试沙箱。

## 实际文件与剩余事项

逐文件 SHA 和新增/修改状态见 evidence/changed-files.json。实现位于 backend/app/api/v1/wechat_auth.py、schemas/wechat_auth.py、services/wechat_api.py、services/wechat_auth.py、models/wechat_auth.py；集成配置、模型导出、路由、SQL 参数脱敏、readiness 和测试隔离支持也列入清单。

新增迁移 c9d1e3f5a767 只创建认证支持表；部署方必须审核后单独迁移，存在微信绑定时降级会拒绝。没有修改 User/PhoneIdentity 的现有唯一约束，没有修改预约 DTO 或业务状态规则。

仍需真实授权测试环境：服务端 AppID/AppSecret、主体资格/权限/额度、隐私说明、实际 HTTPS 和可信代理；真实 code 消费、跨方式同一客户、微信前端接入及 iOS/Android 真机；独占 PostgreSQL 运行与多进程压力测试。账号恢复人工流程尚无公共实现，不能把技术同意版本当成已完成法务审核。任务到此停止，不修改两个客户端。
