# 微信端接入契约

这是已经实现的后端契约，不是待确认的提议。当前源码已通过受控微信 HTTP 替身和临时 SQLite 测试；真实微信能力、部署 HTTPS 和真机仍 NOT_VERIFIED。微信工程未修改。

## 1. 兑换并决定下一步

`POST /api/v1/auth/wechat/phone-login`，JSON：

```json
{
  "phone_code": "GET_PHONE_NUMBER_CALLBACK_CODE",
  "login_code": "SEPARATE_FRESH_WX_LOGIN_CODE"
}
```

两者必须是独立的新凭据，不能交换、复用或当作 JWT。phone_code 只交给 getuserphonenumber，login_code 只交给 code2Session；均为 8–512 字符的 ASCII 凭据，允许字母、数字及 `_+/=-`，额外字段禁止。客户端不能提供 phone、openid、appid、role 或平台 access_token。请求体上限 8 KiB。

新增 login_code 是为了获得当前小程序下稳定的微信身份，防止仅凭回收号码进入旧客户资源。官方手机号响应没有 openid；后端分别验证两种 bearer 凭据与应用归属，不能声称它们具有平台未提供的跨凭据密码学绑定。客户端须在同一用户主动认证流程内获取并保护两种凭据，不得收集或共享他人的 code。

**200**：已存在且一致的微信绑定、PhoneIdentity、有效 client User，返回原有 `TokenResponse`：

```json
{
  "access_token": "<后端签发的 LensFlow JWT>",
  "token_type": "bearer",
  "user": {
    "id": 123,
    "email": null,
    "name": "客户称呼",
    "role": "client",
    "phone": "<现有 UserResponse.phone 联系字段>",
    "created_at": "<服务端账户创建时间>"
  }
}
```

客户端仍须以 Bearer 调用现有 `GET /api/v1/auth/me`，确认同一 id 且 role=client，再建立会话。身份归属以服务端 PhoneIdentity 和 User ID 为准，不能按响应中的联系手机号自行认证或合并。禁用账户由数据库状态拒绝，JWT 中的旧角色不能替代 me 的当前角色。

**202**：没有建立登录会话，返回以下二者之一：

```json
{
  "next_step": "registration_required",
  "proof_token": "<服务端生成的 43 字符不透明证明>",
  "expires_in": 300,
  "consent_version": "client-account-v1"
}
```

`next_step=link_required` 表示已有 PhoneIdentity，但当前微信身份尚未合法绑定；禁止把该响应当作登录。proof_token 无手机号、用户 id 或 API 权限，不是 JWT，只限本次 client 注册/关联确认，5 分钟有效，最多 5 次服务端验证尝试，最终确认单次消费。数据库仅保存其 HMAC 摘要。

## 2. 新客户确认

仅 `registration_required` 可调用 `POST /api/v1/auth/wechat/register`：

```json
{
  "proof_token": "<原响应中的 43 字符证明>",
  "name": "客户称呼",
  "accept_terms": true,
  "consent_version": "client-account-v1"
}
```

称呼输入须为 1–100 字，服务端去除首尾空白且不可全空白。accept_terms 必须是显式 JSON boolean true，不能用 1 或字符串替代。版本必须匹配服务端。客户端需先展示经过审核、对应版本的账户与隐私说明并取得用户同意；字段和审计时间不代表说明文本已完成法律审阅。

成功 **201** 返回同一 `TokenResponse`，固定创建 client，无客户端 role 参数。User、PhoneIdentity 和 WechatIdentity 在同一账户事务中写入；唯一约束阻止并发重复建号。不得把它当作预约成功，也不创建 Order。

## 3. 显式关联旧账户

`POST /api/v1/auth/wechat/link`：

```json
{
  "proof_token": "<本次证明>",
  "email": "<旧账户邮箱>",
  "password": "<旧账户独立密码>",
  "accept_link": true,
  "consent_version": "client-account-v1"
}
```

enroll 或 link 证明都可选择此路径，成功 **200** 返回旧 User ID 的 TokenResponse。必须同时证明微信手机号与旧账户密码，并显式同意。不会按 User.phone 联系资料匹配，不会将新微信身份关联给另一个已绑定客户，也不会替换其他手机号或微信绑定。

**纯手机号旧账户没有独立邮箱/密码时，本接口不能完成首次微信关联**。返回 link_required 后应转支持核验；现有短信 JWT 不能单独替代独立证明。当前没有公共人工恢复、解绑或换绑接口，不得由前端绕过。已合法绑定的客户可直接微信登录，后续短信登录使用同一 PhoneIdentity/User ID。

## 4. 错误与重试

统一格式为 `{code, message, detail}`。422 不回显输入；错误不包含平台原始 errmsg、手机号、code、token、密钥或 SQL。响应 private/no-store。

| HTTP / code | 客户端处理 |
| --- | --- |
| 422 WECHAT_INVALID_INPUT / 413 WECHAT_INPUT_TOO_LARGE | 修正协议或输入；没有兑换调用 |
| 503 WECHAT_NOT_CONFIGURED | 显示未接入/备用认证；由管理员配置，不假装成功 |
| 401 WECHAT_CODE_INVALID | 平台 code 无效、过期或已用；重新获取两种 code |
| 409 WECHAT_CODE_REPLAY | 本后端已接收过其中一个 code；不得再次消费 |
| 503 WECHAT_EXCHANGE_UNCERTAIN / WECHAT_INVALID_RESPONSE | 超时、网络、非 200、异常 JSON/结构等；结果可能已消费，禁止重放原 code |
| 403 WECHAT_APP_MISMATCH | 应用归属不符；停止认证并联系支持 |
| 422 WECHAT_PHONE_UNSUPPORTED | 号码不属于支持的 +86 结构或字段不一致，不建号 |
| 503 WECHAT_TOKEN_INVALID | 只为未来新流程清除服务 token 缓存，不自动重试本次手机号 code |
| 503 WECHAT_PLATFORM_UNAVAILABLE / WECHAT_SERVICE_BUSY | 能力/配置/服务繁忙；手动重新开始，尊重 detail.retry_after |
| 429 WECHAT_RATE_LIMIT / WECHAT_PLATFORM_RATE_LIMIT | 遵守 Retry-After 和 detail.retry_after；等待后获取新 code，不自动重发旧请求 |
| 401 WECHAT_PROOF_INVALID | 证明过期、已用、用途不符或尝试用尽；重新开始 |
| 401 WECHAT_LINK_PROOF_REQUIRED | 旧账户独立证明未通过；可在未过期的证明最多 5 次内手动更正，不自动猜测 |
| 403 WECHAT_ACCOUNT_UNAVAILABLE | 停用、争议冻结或非 client；不建立会话 |
| 409 PHONE_IDENTITY_CONFLICT | 并发或关联冲突；不合并/替换，核对账户或支持处理 |
| 503 WECHAT_AUTH_UNAVAILABLE | 本地数据库或意外结果未能确认；不重放 code/proof，重新开始核对身份 |

所有已进入兑换的 code 先持久化占用，包含 pending/unknown 的记录保留 24 小时；进程崩溃也不会恢复成可消费状态。明确错误和未知结果均不自动重试。

确认请求在最终账户写入前先消费 proof；即使后续事务失败或响应丢失，也不能自动重放 proof。重新获取两个平台 code 后，已成功绑定者会回到同一 User；未成功者重新确认。客户端网络断开时也遵守此规则。

## 5. 配置与交付文件

所有环境默认 `WECHAT_AUTH_ENABLED=false`。服务端配置项见 backend/.env.example：WECHAT_APP_ID、WECHAT_APP_SECRET、独立随机 WECHAT_AUTH_PEPPER（至少 32 字符）、HTTP 超时和全局/IP/身份频控。仍使用现有 JWT 配置，生产必须设置足够强的 JWT_SECRET_KEY，不能沿用示例值。

- 开发：临时数据库和受控 HTTP 替身，不使用真实 code/费用接口。
- 测试/预发布：独立受授权 AppID、凭据、数据和计费额度，经部署方核验后开启；必须实际 HTTPS。
- 生产：先审核并执行迁移 c9d1e3f5a767，再配置密钥与平台权限、隐私指引、HTTPS、可信代理和限流参数；没有自动升级生产库或启用功能。

默认频控跨端点累计：全局 30/min、200/day；ASGI peer 5/min、30/hour；已验证微信身份 10/hour。IP 不从任意请求头读取。入口代理必须配置精确可信转发范围，不能全网信任伪造 X-Forwarded-For。

AppSecret、access_token、session_key 不返回前端。access_token 使用 stable_token 普通模式，在进程内缓存并提前刷新，同进程并发合并；多进程不强制刷新平台 token。凭据变更使缓存键变化。pepper 参与绑定摘要，不能无计划轮换，否则旧微信绑定无法直接识别；须先制订受控迁移与恢复方案。

完整实际 OpenAPI 为 [openapi.json](openapi.json)。详细身份/回收策略见 [security-and-recovery.md](security-and-recovery.md)，测试与未验证项见 [delivery-report.md](delivery-report.md)。
