# M2-R2 Pilot 01：真实平台小额联调与单 API 升级

状态：PREPARED_NOT_AUTHORIZED。本文不继承 M2-R1/S1 的任何 SSH 或写入授权。

## 已准备的可审查成果

- 新 Source：`933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f`。
- 新 tag：`lensflow-m2-auth:933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f`。
- 本机 Image ID：`sha256:370d25e9d9011025f351c499f517187e63bded0b72874941c8dab5b1cb29f420`。
- 归档 config digest：`sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069`。服务器 Docker 存储后端可能用此值作为 Image ID，必须匹配这两个固定身份之一及新 Source。
- 归档：`artifacts/m2-r2/20261102-124439-933d83ab28e1/lensflow-m2-r2-api.docker.tar`，165,570,048 bytes，SHA256 `b5807dfc8e1a945f9f00776ca3936524432af105b95ff4ceeffaa6d7f7330a7c`。
- 仅新增短期联调白名单、UTC 截止和数据库持久累计额度。未替换认证架构、业务模型或 JWT 撤销实现，无新迁移、无新依赖。
- 相关认证回归第一轮 129 passed；调整独立微信试点摘要后 92 passed；6 项部署前拒绝门禁测试通过。真实 PG16 并发及数据库重启验证通过。
- 实际 Docker Compose 合并验证通过：db/proxy/migrate、Volume、网络定义和 API 原有资源限制保持不变。
- 真实 Edge 浏览器完成桌面/390px/深浅主题与网络失败恢复；尚未进行真实身份登录。

## 精确目标与连接预算

- `root@8.138.5.87:22`，ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。
- Engine `12711407-d20e-43a0-817e-81d4f2a255e7`，`/run/docker.sock`。
- 现有 Project `lensflow_s1_de6826c95049bd23`，回环入口 `127.0.0.1:47115`。
- 1 次新的 SSH、最多 1 次认证、1800 秒总限时；批准后写入绝对 UTC 起止时间，最长 4 小时。无自动重连；失败保留证据，不复用旧预算。
- 新发布目录仅 `/opt/lensflow-staging-v3/releases/m2-r2-933d83ab28e1-01`，必须不存在；目录 0700、私密配置/归档/备份 0600。

## 允许的服务器操作

1. 使用冻结的 R1 主机/归属保护函数检查固定主机、Engine、原服务及端口、三个现有容器 ID/健康/镜像/owner/挂载/资源限制、原 Compose 与 R1 override 的 SHA。RAM ≥2 GiB、盘空间 ≥3 GiB；任一异常停止。
2. 对独立 PG 只读确认 revision=`e1a3b5c7d989`、身份表数量和活动短信 challenge 数量。**不迁移、不建数据库、不建数据库角色、不建管理员、不修改已有用户。**
3. 上传这一份 API 归档及私密参数流，远端验 SHA，导入并验证 Image ID/Source；不 pull、不升级依赖、不删除旧镜像。
4. 通过旧 API 进程仅私密读取已有 SMS/WeChat Pepper。非空值原样保留、不导出到本机；若值为空，仅在对应身份/有效 challenge 均为零时首次生成。任何非空弱值或有身份但缺 Pepper 均停止。JWT 和数据库口令不变。
5. 新增一个私密 Compose overlay；始终同时使用原 Compose、原 M2-R1 override 和新 overlay。原 `.env`、原 Compose、原 override 只读且 SHA 保持一致。
6. **仅将 API 加入本 Project 已存在且 owner 匹配的 edge bridge**，并保留 isolated。原 edge 必须非 internal；不新建网络、不连接其他项目网络、不改变 db 网络、不增加监听端口、不修改 daemon/iptables/安全组/CDN/DNS。现有 API 的纯 internal 网络不能承担真实供应商 HTTPS 调用。应用端目的地仍固定为阿里云短信和微信官方 HTTPS 地址，证书验证开启；这不是宿主防火墙级域名白名单。
7. 新镜像运行一次仅配置/源码校验的临时进程，无供应商调用、无迁移。保留一次真实 e1 custom 格式备份，`pg_restore --list` 校验包含撤销表；不恢复覆盖活库、不建立新的恢复库。
8. `compose up -d --no-deps --pull never api` 仅替换 API；原 PG、proxy 镜像/容器/Volume 不变。仅本 Project proxy 允许一次 `nginx -t` 和 reload 刷新上游。
9. 两入口 health/ready=200、匿名 me=401，约60秒有限 CPU/RAM/OOM/重启/宿主服务观察。成功保留新 API；到时由运行时门禁关闭新平台认证，不影响已建立会话的 me/logout 和原管理员密码兼容。

## 普通客户与真实调用预算

- 仅本机 DPAPI 保存的一个获准 +86 手机号（展示掩码 `158****2836`）；微信手机号为同一人。禁止管理员代替客户、自动提权、按历史联系手机号自动合并。
- Pilot ID 固定在 plan.json；同一窗口不换 ID/Pepper 以重置额度。
- 先取得本人的原生 `wx.login`，使用私密 Python 服务端诊断程序最多 2 次 code2session，结果仅保存 AppID 范围内 SHA256 摘要。AppSecret 不进入小程序、JS、URL、截图或日志。此步不创建账号、不消费手机号能力。
- 只有该摘要对应的真实微信身份可以到达手机号交换；同一手机号在服务端再次校验。
- SMS：全窗口最多 **4 次 SendSms 提交**，仅六位数字验证码、审核通过的两个单段模板；超时/未知/失败同样占额度，不自动重试。按当前公开资费估算不超过 0.20 元；不充值、不买套餐、不打开自动续购。账号实际计费仍以账单为准。
- 微信：全窗口最多 **2 次 getuserphonenumber**；另外最多20次内部微信认证 admission（含注册/恢复）。用户必须确认现有免费额度至少覆盖2次，或确认两次费用不超过0.10元；未确认前不执行手机号付费调用/不激活远端试点。
- 不执行 SMS 群发、其他号码发信、账号全量查询或无限查询。密钥权限是否含 SendSms 仍需真实第一次提交验证，失败时停止诊断，不盲重试。
- 微信先首次注册客户，Web 再用同号短信登录，最终要求同一 User ID、role=client。若发现已经注册但无可用显式关联证明，停止，不删号重建或绕过绑定。
- 允许客户通过正常 API 最多创建1条明确标注 M2-R2 的自有测试预约，并用两端客户会话读取本人的预约/订单列表、验证他人资源被拒绝；不付费、不确认拍摄、不生成正式交付。不直接 SQL 造业务订单。
- OTP 和微信原生手机号确认由用户在本机/手机界面输入或点击，不发到聊天、不伪造 getPhoneNumber 事件。

## 微信本机预览配置（不发布小程序）

只将既有 `miniprogram/config/env.ts` 的模式改为 production、wechatPhoneEnabled=true，保留 `https://lensflow.icu/api/v1`、urlCheck=true 和 AppID；不引入 SMS。完成 build/typecheck 后由用户扫码预览并亲自授权。

`account-consent.ts` 保留 `client-account-v1`，将已审核标记和文本用于本次受控试点；本次批准同时确认以下试点说明，可取消，不替代公开上线前完整法律文书审核：

> 本轮为 LensFlow 受控客户联调。你主动授权的微信身份标识和中国大陆手机号将用于创建或关联客户账号、验证登录和访问本人预约、订单及交付资料。平台不会按历史联系信息自动合并账户。短信验证码和微信一次性凭据仅用于身份核验，不作为公开资料。创建或关联账户需要你再次确认；你可以取消并继续浏览。已有账号身份争议请联系支持。

不上传公开体验版、不提交微信审核/发布、不修改其他项目。Web 只运行本机5188验收代理；**本次不发布 Web 前端**。HarmonyOS 真机按用户本轮指示跳过。

## 止损与证明边界

导入前或配置校验失败保持原 API；API 替换后异常，仅在核实新 Image ID/owner 后停止本轮新 API，保留 PG、撤销表、配置、备份与失败证据。**不回滚旧 Auth、不覆盖活库、不删除未知资源、不重启宿主服务。**

本地单元测试、Compose 合并与 PG 并发通过不代表远端驱动已实际执行。远端升级、SMS实收与验证、微信原生手机号授权、客户 JWT 恢复/注销和业务读回均须分别保留真实证据；当前全部为 NOT_VERIFIED。

阿里云依据：[签名详情](https://help.aliyun.com/zh/sms/developer-reference/api-dysmsapi-2017-05-25-getsmssign)、[模板详情](https://help.aliyun.com/zh/sms/developer-reference/api-dysmsapi-2017-05-25-getsmstemplate)、[国内短信价格](https://help.aliyun.com/zh/sms/product-overview/billing-of-messages-sent-to-chinese-mainland/)。本次实际审核结果见 sms-provider-readonly.json；OK仅为请求/提交成功，不证明短信实收。
