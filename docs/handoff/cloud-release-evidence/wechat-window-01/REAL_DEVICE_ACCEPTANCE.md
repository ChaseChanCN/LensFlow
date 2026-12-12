# LensFlow 微信真机验收 · Cloud Release Window 01

日期：2026-11-13（Asia/Shanghai）。方法：**`USER_CONFIRMED_REAL_DEVICE`**。

## 结论与证据等级

用户在本人手机微信中使用现有绑定身份，确认完成客户业务访问、拒绝手机号授权后的提示、一次原生手机号授权、重开恢复、正常退出与微信身份重新登录。此处记录真实手机操作的用户确认，不冒充 agent 直接观察、原始 HTTP 抓包、模拟器或 Mock 结果。

| 项目 | 本轮结果 | 依据 |
| --- | --- | --- |
| 云端微信受限续窗 | `WECHAT_ONLY_WINDOW_VERIFIED` | [result.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/result.json) |
| 官方预览码 | 用户手动在开发者工具生成；截图已保留 | [用户预览码截图](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/user-manual-preview-20261113.png) |
| 微信既有客户身份、本人业务可见 | `USER_CONFIRMED_REAL_DEVICE` | [identity-01](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/real-device-identity-01.json) |
| 原生拒绝反馈、一次手机号授权后恢复原客户业务 | `USER_CONFIRMED_REAL_DEVICE` | [phone-01](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/real-device-phone-01.json) |
| 重开、退出后登录保护、微信恢复后原业务 | `USER_CONFIRMED_REAL_DEVICE` | [session-01](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/real-device-session-01.json) |
| 新续窗工具本地检查 | 81 passed；Ruff 通过，仅证明工具边界 | [local-validation.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/local-validation.json) |
| 正式小程序上传、隐私合规、审核与发布 | `NOT_VERIFIED`；本轮未发布 | 预览版本不能作为正式发布凭据 |

## 实际操作记录

1. 用户手动生成官方小程序预览码，截图显示失效时间为北京时间 12:06；agent 当时核对为 11:41，码仍有效。未解码二维码载荷。
2. `call_f2e1dccd7f924d8f8a85561b3c7b501b`：用户确认“已进入客户订单页，看到自己的业务”。未要求用户传递 code、Token 或原始响应。
3. 从“我的”正常退出，再进入“登录客户账户”；先拒绝一次原生手机号授权，再主动授权一次。`call_ba9de2e0373c40aa95ff221e98b4a700`：用户确认“拒绝提示正常，授权后恢复原客户并看到原业务”。未提交新客户创建或额外关联表单。
4. `call_e442923e22634a2c9e6fc283e321a040`：用户确认“重开正常，退出后需登录，微信恢复后原业务正常”。没有再次要求手机号授权。

本轮获准的一次手机号授权已经完成，**不得为重复验收再次发起手机号交换**。若后续出现未知结果，不自动重试或以新窗口重置累计额度。

## 环境、窗口与额度边界

- AppID：`wx17b8a71f38932e97`；代码配置 API：`https://lensflow.icu/api/v1`，production，`useMock=false`。真实客户端请求没有被替换为合成 `wx` 实现。
- 窗口：`2026-11-13T03:29:39Z` 至 `2026-11-13T07:29:39Z`，即北京时间 **11:29:39～15:29:39**，不自动延期。
- 续窗时实测 SMS 为 **3/3**、微信身份为 **0/20**、微信手机号为 **0/1**；这是服务器续窗完成时的值，**不代表真机步骤完成后的新查询**。未再次连接 ECS 查询当前计数。
- 同一 pilotID 与累计桶保留，短信剩余额度为 0。续窗程序供应商调用数为 0；不能把该值扩展解释为随后客户端的调用数为 0。
- 当前 API 容器：`df95db1bf6d6bd4b105d1ebca47c5ace4229d058b79f8e7add26fead862d0ba3`。镜像仍为 `sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`，PG/proxy 保留；本轮不迁移、不建号、不重发短信、不新建业务。

## 开发者工具问题的真实边界

此前两次官方 CLI `preview` 均返回微信 **code 10：需要重新登录**，尽管进程退出码为 0，仍明确记为失败；见 [attempt-01](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/preview-attempt-01.json)、[attempt-02](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/wechat-window-01/preview-attempt-02.json)。中间用户扫码恢复工具登录，CLI `login` 成功、`islogin=true`，也未被当作预览成功。后续使用的是**用户手动生成的官方预览码**，没有把失败 CLI 结果改写为成功。

## 接口结构（来自实际代码，不是本轮抓包）

以下以 `https://lensflow.icu` 为 origin；所有 code 与 Token 均为占位符，不包含真实凭证，不能直接复制占位符执行。接口前缀依据 [main.py:124](C:/Users/Chase/Desktop/LensFlow/backend/app/main.py:124)。请求模型依据 [wechat_auth.py:21](C:/Users/Chase/Desktop/LensFlow/backend/app/schemas/wechat_auth.py:21)，路由依据 [wechat_auth.py:111](C:/Users/Chase/Desktop/LensFlow/backend/app/api/v1/wechat_auth.py:111)。

| 方法与路径 | 请求与鉴权 | 代码定义的结果 |
| --- | --- | --- |
| `POST /api/v1/auth/wechat/login` | 不携带旧 Bearer；JSON `{"login_code":"<FRESH_WX_LOGIN_CODE>"}` | 既有绑定客户：200，`TokenResponse`；未绑定等情况走错误契约，不自动创建账户 |
| `POST /api/v1/auth/wechat/phone-login` | 不携带旧 Bearer；JSON `{"phone_code":"<FRESH_GET_PHONE_NUMBER_CODE>","login_code":"<SEPARATE_FRESH_WX_LOGIN_CODE>"}` | 既有绑定客户可返回200 `TokenResponse`；202仅表示需要后续注册或关联确认，本轮不据此提交新账户 |
| `GET /api/v1/auth/me` | `Authorization: Bearer <CUSTOMER_SESSION_TOKEN>`，无请求体 | `UserResponse`，用于客户端独立核验会话身份 |
| `POST /api/v1/auth/logout` | 同一客户 Bearer；客户端发送 `{}` | 代码执行撤销，成功响应 `{"message":"Logged out successfully"}`；本轮没有直接重放旧 Token |
| `GET /api/v1/customer/orders?limit=20&after=0` | 客户 Bearer；无请求体 | `Page[CustomerOrder]`：`items`、`next_after`；按 `Order.client_id == user.id` 过滤 |
| `GET /api/v1/customer/bookings?limit=20&after=0` | 客户 Bearer；无请求体 | `Page[BookingResponse]`：`items`、`next_after`；按 `Booking.client_id == user.id` 过滤 |

`TokenResponse` 字段为 `access_token: string`、`token_type: "bearer"`、`user: UserResponse`，见 [auth.py:46](C:/Users/Chase/Desktop/LensFlow/backend/app/schemas/auth.py:46)。两个微信 code 用途不同，Pydantic 明确拒绝二者相同及额外字段；不接受客户端自称的 OpenID 或已验证手机号。客户列表代码见 [customer.py:91](C:/Users/Chase/Desktop/LensFlow/backend/app/api/v1/customer.py:91)，注销/me 见 [auth.py:129](C:/Users/Chase/Desktop/LensFlow/backend/app/api/v1/auth.py:129)。上述状态码和字段是**代码契约**，没有伪装成本轮逐请求采集的响应。

## 客户身份与管理员隔离说明

客户端 [auth.ts:10](C:/Users/Chase/Desktop/LensFlow-Wechat/miniprogram/services/auth.ts:10) 的 `parseCustomer()` 强制 `role === 'client'`；[verifyCandidate():70](C:/Users/Chase/Desktop/LensFlow-Wechat/miniprogram/services/auth.ts:70) 分别校验登录响应及同一候选 Token 的 `/auth/me`，两者都须为客户角色且 ID 相同，通过后才建立内存会话。这是实际代码检查，说明客户端不会把普通管理员角色响应直接接收为客户会话。

本轮用户确认原客户业务可见，与既有双身份方案相符；但没有独立采集运行时 UID，因此**不把这项用户确认写成实测 UID5**，也不据此宣称同枚客户 Token 已通过 B 端管理 API 的 HTTP 负向验收。

## 仍为 NOT_VERIFIED

- 同枚客户 Token 对平台/企业管理 API 的真实 HTTP 拒绝、另一客户或跨公司数据隔离。
- 注销前同一枚旧 Token 的直接重放401、精确 Token 过期与数据库重启后的此枚会话行为。
- 真实运行时 UID 的独立采集、真机后供应商累计计数与实际扣费明细。
- 照片权限、真实修图、选片提交与正式交付；本轮未为验收新建或分配业务数据。
- 全新微信身份注册、不同微信/手机号冲突、完整跨账号切换矩阵。
- 正式小程序隐私合规、审核、上传发布；当前是官方预览，不是已发布正式版。

本记录未重新执行测试、联网、读取 Token、收集 code 或修改后端/客户端代码。用户确认、代码审计、本地测试与远端收据分别保留，不相互替代。
