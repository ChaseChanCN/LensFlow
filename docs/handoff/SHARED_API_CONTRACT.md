# LensFlow Unified Auth Contract — M2 v1

本地代码契约，2026-11-02。唯一来源：主项目 FastAPI OpenAPI 与本文件。后端原有业务 URL、User ID、订单归属、MediaGrant、CAS 和正式 Delivery 边界保持不变。新增认证迁移尚未发布 ECS。

## 兼容性与授权

- **有意收紧**：所有公开注册仅接受 `role=client`（或省略）。`photographer/admin` 返回 422；旧账号已授予的角色及密码登录兼容开关保持不变。客户端移除自选高权限角色。管理权限仍由受控管理流程授予。
- 标准成功体仍为 `{access_token,token_type:"bearer",user:{id,email:null|string,name,role,phone:null|string,created_at}}`。Token 仅通过 `Authorization: Bearer …`，不得出现在 URL。JWT `exp` 为 Unix 秒；本地解析不构成鉴权，`GET /auth/me` 才是恢复用户与角色的权威来源。
- `/api/v1/auth/logout` 持久撤销当前 JWT；另一个会话不受影响。注销失败时客户端清本机状态并说明服务端撤销未确认。无 refresh API；过期需重新登录。旧部署尚未具备本轮新增语义。
- 错误为 `{code,message,detail}`，认证非法输入不回显验证码、平台code或密码。私有响应 `Cache-Control: private,no-store`。401 失效会话；403 无权限；409 身份/一次性凭据冲突；413 输入过大；422 格式错误；429 限流（`Retry-After`）；503 配置/供应商/数据库不可用。503 或超时不得自动重放计费短信或微信 code。

## SMS — Web / HarmonyOS

| 方法/路径（前缀 /api/v1） | 输入 | 成功 | 鉴权 |
|---|---|---|---|
| POST /auth/sms/codes | `{phone,purpose:"register"|"login"}`；可选 `X-Device-ID` 8..128 位字母数字点下划线横线 | 202 `{challenge_id,expires_in,resend_after,delivery_status}` | 匿名；不得传任意账号ID/IP |
| POST /auth/register | `{phone,challenge_id,code,name,role?:"client"}` | 201 TokenResponse | 对应 register challenge |
| POST /auth/login | `{phone,challenge_id,code}` | 200 TokenResponse | 对应 login challenge |
| POST /auth/sms/link-login | `{phone,challenge_id,code,email,password}` | 200 TokenResponse | login challenge + 旧账户密码的双重证明 |
| POST /auth/login（兼容） | `{email,password}` | 200 TokenResponse | 管理员或显式开启旧密码登录 |
| GET /auth/me | 无请求体 | 200 UserResponse | Bearer |
| POST /auth/logout | 无请求体 | 200 `{message}` | Bearer，持久撤销当前token |

手机号仅 11 位大陆号码或 `+86` 前缀，服务端规范化为 `+86…`。验证码6位数字字符串；challenge_id为32位十六进制。用途不可混用。

默认有效期300秒、冷却60秒、最多5次错误。可配置 TTL 60..600秒、冷却30..300秒、最多错误1..5次。响应时效为整数，客户端不得写死300/60。发送前进行持久数据库限流：全局分钟/日、手机号小时/日、IP小时、设备小时/日、已有身份账号小时。设备标识可伪造，仅为附加限制，不能替代IP/全局约束；仅信任ASGI peer，代理拓扑须独立审核。

`delivery_status=accepted` 仅表示真实供应商受理，不代表到达或校验成功。`mock` 仅 `APP_ENV=test + SMS_PROVIDER=mock + SMS_ENABLED=true`，用于隔离测试，不能在真实客户端配置中当作发信成功。真实 Provider 默认关闭，不向客户端暴露AccessKey或验证码，无调试取码HTTP接口。

已验证手机号归 `PhoneIdentity`，历史 `User.phone` 字段不参与自动合并。旧账号关联必须同时证明旧密码与该手机号控制权；冲突409，不转移用户ID、不修改其他订单归属。

## 微信小程序

不依赖短信，不持久化 session_key / AppSecret / 平台 code / proof。已完成手机号绑定的用户可使用单独的身份恢复接口；首次授权必须用户主动点击原生手机号按钮。

| 方法/路径（前缀 /api/v1/auth/wechat） | 输入 | 输出 |
|---|---|---|
| POST /login（本轮新增） | `{login_code}`，新 `wx.login` code | 已绑定active client：200 TokenResponse；未知微信：409 `WECHAT_PHONE_AUTH_REQUIRED`，引导主动授权手机号，不创建账号 |
| POST /phone-login（已有） | `{phone_code,login_code}`，两种不同新凭据 | 已绑定一致身份：200 TokenResponse；首次：202 `{next_step:"registration_required"|"link_required",proof_token,expires_in:300,consent_version:"client-account-v1"}` |
| POST /register | `{proof_token,name,accept_terms:true,consent_version:"client-account-v1"}` | 201 TokenResponse，仅client |
| POST /link | `{proof_token,email,password,accept_link:true,consent_version:"client-account-v1"}` | 200 TokenResponse，明确双重证明关联 |
| POST /bind（本轮新增） | `{proof_token,accept_link:true,consent_version:"client-account-v1"}` + Bearer | 200 TokenResponse，需近5分钟重新认证的既有client会话；支持没有密码的SMS账户；不匹配原PhoneIdentity则409 |

`/login` 不兑换手机号、不读取 `User.phone`、不跨账号合并。code在调用上游前以HMAC摘要持久占用，跨worker/重启不可重复消费；成功、拒绝或未知结果均需获取新code。未知账号的手机号确认仍复用现有 `/phone-login`，不另造账户系统。客户端拒绝授权后保留受限浏览或主动重试，不自动弹出SMS。

`/bind` 不能仅凭同号或proof认领旧账户，必须持有该账户经过服务器校验且JWT `iat` 距现在不超过300秒的会话。缺失/过旧iat返回401 `AUTH_REAUTHENTICATION_REQUIRED`；原有无iat的会话可继续普通业务，但关联身份必须重新登录。跨设备取得既有会话需要单独的可信交互，不能把此API当成自动跨端合并。现有密码双证明 `/link` 保留。

共享业务合同继续使用已有 customer API、独立me核验与MediaGrant。未正式Delivery的Rendition不可显示为客户成品。客户端目录为独立文件树，共享契约需记录此版本及主文件SHA，不能假设自然同步。
