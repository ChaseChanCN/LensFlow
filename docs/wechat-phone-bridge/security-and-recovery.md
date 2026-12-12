# 身份安全与回收策略

## 当前事实

主项目原本只有 User、独立已验证 PhoneIdentity、SmsChallenge/SmsRateBucket。PhoneIdentity 以规范化手机号为主键，user_id 唯一。User.phone 可为空且不唯一，是联系资料；没有从它推导已验证身份。现有 sms/link-login 要同时证明旧邮箱密码和短信。短信登录允许 client/photographer；新微信桥接仅允许 client，不改写角色。

新增 WechatIdentity 只是 User 的外部身份绑定，AppID + OpenID HMAC 摘要唯一，AppID + User ID 也唯一。没有第二套客户表，没有微信 JWT，也不使用 unionid 自动合并。手机号仍属于原 PhoneIdentity。最终角色和 is_active 来自当前 User；me 保持原有数据库检查，禁用账户的已有 JWT 也被拒绝。

## 号码回收

重新证明当前持有手机号，不能证明拥有该号码历史客户资源。桥接只有在微信绑定、PhoneIdentity 和 User 一致时直接签发 JWT。新微信身份遇到既有 PhoneIdentity，只得到短期 link_required 证明；必须旧邮箱密码的独立证明，不能用刚由同一号码取得的短信 JWT 代替。没有密码的纯手机号旧客户需独立支持恢复，本轮未提供能绕过它的人工确认 API。

当前短信登录本身仍按已有 PhoneIdentity + 当前短信证明工作，**无法自动识别未报告的号码回收**。本任务没有声称替所有历史短信账户解决回收风险。运营必须提供独立恢复核验和争议受理：已报告疑似回收、账户争议或接管时，先按现有 User.is_active=false 暂停账户，使微信、短信以及 me/受保护资源共同拒绝；审核独立历史证据，不能仅以新手机号短信为凭。重新分配手机号、解绑微信、转移资源都需另一个获授权的恢复操作，不能直接通过当前公共桥接完成。

旧 User.phone 与新验证号码相同但无 PhoneIdentity 时，可经明确同意建立独立新客户；旧 User ID、订单和其他资源原样保留。客户若要关联旧邮箱账户，可选择旧密码双重证明路径，保留原 User ID。系统不会凭联系号码自行决定哪一套历史资源归谁。

## 重放、并发与隐私

两个 code 的 HMAC 占用记录在平台调用前提交，数据库唯一约束阻止跨进程双重消费。两类 code 使用同一占用命名空间，交换字段或换搭配也不能重用已占用凭据。HTTP 超时、异常 JSON、平台忙及崩溃残留 pending 都不自动重放。占用保留 24 小时，超过平台有效期；清理每次限量，非无限后台任务。

有效期不是物理清除时限：每表每次最多清理 100 条过期行，由合法认证请求触发；停用功能或没有流量时，过期记录仍可能留存，部署方须安排符合保留策略的维护。过期证明始终不能再认证。

确认凭据随机 256 bit、仅保存 HMAC、AppID/用途/号码/OpenID 摘要受服务端约束，5 分钟到期且最多 5 次尝试。确认前消费证明，再在同一账户事务中写 User、PhoneIdentity、WechatIdentity；唯一约束处理并发失败，回滚不会遗留第二个 User。证明已消费但响应未知时重新开始，不补发确认请求。

AppSecret、服务 token 和 session_key 不写入数据库；token 仅在受信任后端进程缓存。证明中的手机号是短期认证数据，和现有 PhoneIdentity 一样依赖数据库访问控制、备份权限和主机保护，不假称已做字段加密。原始两种 code 不落库，JWT 只在成功响应返回。上下文日志过滤覆盖 httpx/httpcore，SQL 参数统一隐藏，新路由即使 debug 也不反射校验输入或异常。运维代理/APM同样不得记录请求/响应体及敏感 query；应用过滤不能替代基础设施配置。

调用固定官方 HTTPS 主机，不接受客户端 URL/代理，TLS 校验保持开启，不跟随重定向、不使用环境代理。默认连接 2 秒、连接池 1 秒、读写 5 秒，响应上限 16 KiB；HTTPX 分阶段超时与流读取耗时检查不能等同进程级硬截止 SLA。平台原始 errmsg 不下传。服务器时钟需正常同步，手机号 watermark 只接受过去 330 秒到未来 30 秒范围及正确 AppID，号码字段须一致且为中国大陆 +86。

微信服务端手机号响应没有 OpenID，因此不能声称平台把 getPhoneNumber code 与 wx.login code 加密绑定到了同一自然人。两种 bearer 凭据在同一主动认证流程中分别验证；稳定绑定的保护依赖它们未被窃取和现有账户独立证明，不替代微信账号自身安全。

## 配置、迁移与真实验收

服务默认禁用，缺配置返回 503，不生成手机号。凭据只在受信任后端配置，不能写入仓库、前端或示例。示例文件没有填入真实密钥，真实 .env 未修改。JWT 仍沿用当前签发与 me 机制；现有 logout 不做全局 JWT 吊销，紧急争议必须停用 User，不能把客户端退出当作服务端全局撤销。

新增迁移 c9d1e3f5a767 仅创建四张认证支持表，不修改预约、订单、照片等字段或规则；不自动升级业务库。降级遇到实际 WechatIdentity 绑定会拒绝，防止静默丢失身份。已验证临时 SQLite 升降级和旧身份/关联保留；PostgreSQL 已生成离线 DDL，实际 PostgreSQL 运行、跨进程并发和真实迁移仍需指定的独占环境，不冒充已验证。

官方依据及本轮下载原文保存在 evidence/official-*：

- [原生手机号能力](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/getPhoneNumber.html)
- [getuserphonenumber](https://developers.weixin.qq.com/miniprogram/dev/server/API/user-info/phone-number/api_getphonenumber.html)
- [code2Session](https://developers.weixin.qq.com/miniprogram/dev/server/API/user-login/api_code2session.html)
- [stable_token](https://developers.weixin.qq.com/miniprogram/dev/server/API/mp-access-token/api_getstableaccesstoken.html)

没有调用真实微信接口或短信。真实 AppID/AppSecret、主体权限/额度、微信兑换、客户端接入和真机全部 NOT_VERIFIED；本次代码交付不表示已部署或生产上线。
