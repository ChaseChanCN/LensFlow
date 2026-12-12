# LensFlow Unified Auth / SMS / WeChat — M2

2026-11-02。本轮是本地增量开发，没有部署、重建 Docker、修改远端配置或运行远端迁移。保留原摄影工作流、设计系统、粒子、图像算法、订单ID及正式Delivery边界。

## 接管与版本身份

| 文件树 | 实际关系 | 分支 / 起始HEAD |
|---|---|---|
| LensFlow | 主工作树 | design-system / 02eeb17bf3e7c35be9486bf84e0d854098450e81 |
| LensFlow-Wechat | 与主项目共享.git的worktree | dev/wechat / b878566ca5a6b103200ab8d0201cc389c25fc010 |
| LensFlow-HarmonyOS | 独立仓库，无remote、未有首次提交 | codex/h0-h1 / UNBORN |

没有将它误认为另外的 LensFlow-Harmony worktree。三树原有未提交成果保留，无reset/clean/checkout/commit/push。机器可读基线：`m2-evidence/audit-baseline.json`。

四份CodeArts Handoff均实际存在，已读取，未执行其中部署/删除命令。文档报告既有发布Source `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`、API `8df4b957…`、head `d0f2a4b6c878`；这是既有部署身份，不是本轮新增源码的身份。公网健康响应只有应用版本0.1.0，不能独立证明镜像/源码hash；未通过SSH重查。部署Handoff中的“12月1日合成登录deadline在4小时内”与现有源码校验不一致，不能作为本轮认证已上线或可开启的依据。保留原文件而不替写历史结论。

## 复用与实现

保留 SQLAlchemy User、PhoneIdentity、WechatIdentity；一个稳定User ID可有密码、验证手机号、微信身份。无需再建平行账户体系。User.phone仅资料字段，禁止按其匹配或合并账户。

1. 公开邮箱兼容注册及SMS注册均只允许client。客户端去除高权限自选。已有摄影师/管理员角色及其订单归属不变。`scripts/create_admin.py`保留；新增受控shell CLI `scripts/grant_photographer.py`，要求显式两次确认同一ID，只对active client授权并记录AuditLog，不提供HTTP提权入口，不自动运行。
2. SMS复用现有阿里云SendSms实现，加独立Provider门面与仅测试环境的Mock。真实供应商默认关闭；无自动付费重试，无取码HTTP接口。Mock仅APP_ENV=test、显式SMS_PROVIDER=mock、SMS_ENABLED=true及独立pepper，响应明确mock，不伪造发信。现有登录模板SMS_512641429明示5分钟，因此该模板配合大于300秒TTL会拒绝配置；可配置上限600秒不代表允许原模板超时。
3. SMS维持6位CSPRNG数字、HMAC摘要、数据库原子验证/单次消费。TTL、冷却、错误次数可配置。发送前持久预留全局/手机号/IP/设备/已有账号限额，失败或未知发送也不退回预算。设备标识只是附加限制，不能代替IP或身份。
4. 新增 `POST /auth/wechat/login`，只消费新的wx.login code、恢复已绑定active client，不兑换手机号、不创建账户。未知身份409后由用户主动原生授权手机号，继续复用双code `/phone-login`、显式 `/register` 和旧密码双证明 `/link`。
5. 新增 `POST /auth/wechat/bind`，支持已经登录的SMS-only客户显式绑定微信；要求近5分钟重新认证JWT和一次性手机号proof，同时核对PhoneIdentity归属。拒绝跨用户、同号认领、自动换绑与缺少新近认证的历史会话。跨设备安全获得旧会话仍需明确交互，此接口不替代该过程。
6. `POST /auth/logout`由客户端清理扩展为持久撤销当前JWT。仅存JWT SHA256及用户/有效期，不存原JWT；其他会话有效。检查合并进原User查询的索引NOT EXISTS，不为每次请求增加SQL往返。JWT增加jti/iat，旧JWT仍可普通业务，身份绑定需重新认证。
7. 普通Auth增加8KiB输入上限与私有校验错误，不回显OTP/密码；OpenAPI明确统一错误模型。Wechat原有保护及code/proof跨worker持久占用继续复用。

Web默认SMS、保留管理员密码与旧账号显式关联；会话恢复需/auth/me、取消过时请求、跨账号缓存清理及服务器注销接线。详见 `WEB_AUTH_M2_HANDOFF.md`。

## API合同

唯一人工合同：`SHARED_API_CONTRACT.md`，M2 v1。实际FastAPI生成的请求/响应/错误Schema：`m2-evidence/auth-openapi.json`，11个Auth路径。共享合同SHA256：`6fef5c0916b8daf4d840f1decc998f4ba013a7ab0eb05b5967a8d3b6b746ef70`，两端有显式版本引用。

示例（占位符，不是真实凭据）：

```http
POST /api/v1/auth/sms/codes
Content-Type: application/json
X-Device-ID: example-installation-id

{"phone":"+8613800138000","purpose":"register"}
```

```json
{"challenge_id":"<32 hex>","expires_in":300,"resend_after":60,"delivery_status":"accepted"}
```

```http
POST /api/v1/auth/register
Content-Type: application/json

{"phone":"+8613800138000","challenge_id":"<challenge id>","code":"<6 digits>","name":"称呼","role":"client"}
```

响应201标准TokenResponse；短信登录改为login用途和 `/auth/login`，不带name/role。发送202仅表示供应商受理；真实送达和认证成功是另外的状态。

```http
POST /api/v1/auth/wechat/login
Content-Type: application/json

{"login_code":"<fresh wx.login code>"}
```

200标准TokenResponse，未知微信409 `WECHAT_PHONE_AUTH_REQUIRED`；重放409、失效401、平台不可用503。不得自动复用同code或回退SMS。

## 迁移、数据保护与发布边界

唯一新增迁移 `e1a3b5c7d989`，接在d0f2a4b6c878后，仅建revoked_access_tokens和过期索引；不改User/Order/Photo等业务表、不回填/合并用户。`schema_readiness`要求新head，防止未迁移即提供新版认证。

已在一次性SQLite验证旧用户保持、升级、过期后降级；存在有效撤销记录时拒绝降级，防止重新激活已退出JWT。PG离线DDL见 `m2-evidence/auth-postgres-upgrade.sql`，无连接；真实PostgreSQL迁移本轮NOT_VERIFIED，未为此重启旧Docker。

后续发布必须独立申请：先新建隔离PG验证迁移/身份/并发/回退；备份现有DB与身份映射，停写/排空后执行受审查迁移，再发布新应用和检查ready。不得直接回退到忽略撤销的旧应用而复活已注销会话；应等待相关Token有效期结束或在另行批准的密钥轮换/会话失效方案下处理。禁止擅自删表或修改其他项目。

现有S1 staging保护器明确禁止外部SMS/WeChat和未审查Origin。不能只翻转生产服务器的开关或将环境名改成production来绕过它。真实Auth集成需另行审查专用发布profile、凭据、供应商资格/预算、固定出站与代理信任链；本轮没有放宽旧S1保护，也没有修改运行配置。已签发MediaGrant继续遵守既有短期契约；本轮单JWT注销不重写Delivery/MediaGrant业务状态机。

## 实际验收与证据

测试统一使用conftest在导入应用前建立的系统临时SQLite和上传目录；开发DB和storage_local做只读前后指纹断言。后台会话、通知被隔离，临时目录会话结束清理。

- 第一轮Auth回归116通过，含真实loopback TCP API，SMS/WeChat上游替身；新M2及分页定向18通过，另有元数据/关键词SQL回归各1通过。
- 完整回归实际802通过、7失败、159跳过；6项为新增撤销查询超出已有SQL预算，已改为合并User查询且未放宽原分页/权限断言。另1项为旧staging注册测试提交photographer却预期403，已改为合法client验证403门禁，并分别验证photographer/admin为422且未创建用户。修正后25项相关回归全部通过，另有1项真实模板TTL配置测试通过。**没有再次全量重跑，不能称整套最终全绿。** 首次从backend直接启动的全量收集还曾因根scripts不在Python路径失败，已用明确PYTHONPATH运行，失败日志保留。
- 本轮后端目标文件Ruff通过：`m2-evidence/backend-ruff-final.log`。没有升级依赖。
- Web41测试、tsc、构建通过；Lint零错误、4项原有警告。真实浏览器因两种Headless启动失败，以及CUA/Computer Use初始化kernel assets路径失败，NOT_VERIFIED。
- 微信795测试、TypeScript/Lint/构建通过；开发者工具375px浅/深色和虚拟拒绝授权通过；实际编译客户端JS通过loopback到FastAPI验证同ID恢复、注销和重放。wx.request为Node HTTP测试适配、平台为替身，不是微信真实网络/授权。
- Harmony294测试、check:m2 11/11、API24 Hvigor编译通过。设备/模拟器/真实AssetStore操作以Harmony报告为准，不把未签名HAP构建当真机联调。旧H5历史指纹检查失败保留，新M2证据独立存储。
- 轻量本地集成服务使用新临时SQLite和独立media、900秒期限、四类合成凭据；微信测试只消费预制合成code。没有公开debug取码、真实发信或公网账户写入。本轮5183 Vite已按归属停止，原5173保留；后端定时停止、删除临时私有控制文件与临时DB目录，清理记录见总验收。

公网只读证据 `m2-evidence/public-https-readonly.json`：TLS1.3、域名证书有效至2027-01-31；HTTP301到HTTPS；首页/health/ready200；无Token的me/orders/photo preview401，私有API no-store。未做真实用户授权读取、CDN全链路浏览器/设备测试，也未核验远端镜像hash。其他域名未访问或修改。

## 修改文件

- `backend/app/core/{config,security}.py`、`app/deps.py`
- `backend/app/api/private_auth.py`、`app/api/v1/{auth,wechat_auth}.py`
- `backend/app/schemas/{auth,sms_auth,wechat_auth}.py`
- `backend/app/services/{sms_provider,sms_auth,aliyun_sms,wechat_auth,auth_session,schema_readiness}.py`
- `backend/app/models/auth_session.py`、`app/models/__init__.py`
- `backend/alembic/versions/e1a3b5c7d989_auth_token_revocations.py`、`.env.example`
- `backend/scripts/{grant_photographer,m2_integration_server}.py`
- `backend/tests/test_unified_auth_m2.py`及原注册/订单/照片/选片/交付测试中受角色收紧影响的测试数据准备；高权限测试用户改由隔离测试操作员创建，公开注册测试明确拒绝提权。
- Web文件逐项见 `WEB_AUTH_M2_HANDOFF.md`；两端文件逐项见各自仓库handoff；本目录合同/证据。

## 尚未验证

真实阿里云送达/回执、微信主体/原生手机号资格及真授权、生产新Auth能力、真实PG新迁移、当前ECS上三端新认证到完整客户业务闭环均NOT_VERIFIED。真实联调必须获得供应商/主体配置、受控测试账户/设备和独立发布批准，不使用公网真实客户做破坏性测试。
