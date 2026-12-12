# LensFlow M2-R2 · 真实平台联调记录

更新：2026-11-02。阶段：本地安全准备与实际浏览器验收完成，等待本轮真实调用及远端变更批准。**尚未完成真实 SMS / 微信客户登录，不能视为 M2-R2 完成。**

## 本轮已执行

### 阿里云真实账户只读审核核验

使用用户私密凭据对固定签名和两个模板执行3次 HTTPS 元数据查询，没有 SendSms 调用、充值或套餐购买。

| 查询 | 实际结果 | 说明 |
|---|---|---|
| GetSmsSign / 时隙摄影工作室 | Code=OK，SignStatus=1 | 签名已审核通过 |
| GetSmsTemplate / SMS_512571445 | Code=OK，TemplateStatus=1，TemplateType=0 | 注册验证码，代入6位数字并包含签名共51字符 |
| GetSmsTemplate / SMS_512641429 | Code=OK，TemplateStatus=1，TemplateType=0 | 登录验证码，代入后共49字符 |

登录模板 RelatedSignName 实际为“珠海市香洲区时隙摄影”，不同于拟发送签名。保留实际返回值，不擅自换签名；申请关联信息与实际发送签名适用性、SendSms权限、账号余额、运营商送达均须在真实试点中分别验证。审核成功不能替代实收与 OTP 核验。

证据：[sms-provider-readonly.json](docs/handoff/m2-r2-evidence/sms-provider-readonly.json)，含三次真实 RequestId，不含 AccessKey/Secret。

### 最小后端试点补丁

- 保持现有认证、角色、数据库、版本 e1a3b5c7d989 和 JWT 持久撤销机制；无新表、迁移或依赖。
- 仅公共 Staging 的 auth-m2-r1 profile 增加私人手机号/微信主体白名单、最长4小时 UTC 窗口与累计额度。
- SMS 全窗口上限4次、微信手机号上限2次、微信认证 admission 上限20次。失败/未知也消耗预留额度，不退款式重试、不跨分钟/日期重置。
- 额度使用现有 SmsRateBucket / WechatRateBucket，提交发生在供应商 I/O 前。正常开发/测试/生产设置不受该 Staging 试点门禁影响。
- 微信试点主体摘要与持久身份 HMAC 分离；不为了建立白名单而轮换或导出现有身份 Pepper。
- 普通客户试点不允许通过 SMS 注册/登录摄影师或管理员。过期只关闭平台认证 admission；me、logout、管理员兼容入口保持原业务逻辑。

### 实际自动化执行记录

| 命令 / 执行范围 | 实际结果 | 证据边界 |
|---|---|---|
| backend: `python -m pytest tests/test_auth_pilot.py tests/test_auth_staging_profile.py tests/test_sms_auth.py tests/test_wechat_auth.py tests/test_unified_auth_m2.py -q` | 129 passed，17 warnings，171.78s | 隔离 SQLite 与临时上传目录；供应商为测试替身；尚未计为真实发信 |
| 独立微信试点摘要调整后：`python -m pytest tests/test_auth_pilot.py tests/test_auth_staging_profile.py tests/test_wechat_auth.py -q` | 92 passed，7 warnings，101.91s | 与上轮重叠，不能相加成221项独立测试；这是最终微信相关源码回归 |
| `python -m pytest scripts/m2_r2/tests -q` | 6 passed，最终0.19s | 负向门禁：资源不足、容器身份、旧 revision、目录冲突、edge归属、输入截断；不是远端执行证明 |
| backend变更文件及 `scripts/m2_r2`、remote_pilot.py Ruff | 通过 | 无新依赖 |
| frontend: `npm run build` | 通过 | TypeScript + Vite；只生成本机产物，未发布 |
| frontend: `npm run lint` | 退出0，4条既有警告 | ParticlePortrait依赖、AssetGrid库兼容、DarkroomVideoBackground两处effect警告；未修改这些模块 |
| `python -m scripts.m2_r2.verify_overlay` | DOCKER_COMPOSE_API_ONLY_DELTA_VERIFIED | 真实Docker Compose配置合并，合成参数；未启动业务容器 |
| `python -m scripts.m2_r2.local_pilot_pg` | REAL_POSTGRES_PILOT_VERIFIED | 独立真实PG16与新API镜像，不是模拟PG，不是完整S1部署 |

真实PG：16个并发 SMS reservation 仅4个通过、12个429；16个微信手机号 reservation 仅2个通过、14个429。数据库容器重启后，新API客户端进程再次请求仍被限额拒绝。所有测试容器、卷、网络和临时配置均已移除。证据：[真实PG结果](docs/handoff/m2-r2-evidence/lf_m2r2_c9f2bcaf2abf9ac6/result.json)。

失败证据保留：首次镜像构建将裸Image ID错误解析为仓库名；修正为事前/事后核验的本地R1 tag后成功。PG测试最初因local日志驱动max-file=1不支持压缩而启动失败，随后修复；第一轮残留的Created容器及专属卷也已核实owner并清理，清理追证在原失败目录。另一次测试输出受SQL调试日志影响，已关闭调试并采用明确结果帧。上述失败均未计为通过，也未访问ECS。

### 新镜像

Source：`933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f`。

本机Image ID：`sha256:370d25e9d9011025f351c499f517187e63bded0b72874941c8dab5b1cb29f420`。

归档config digest：`sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069`。

API归档165,570,048 bytes，SHA256：`b5807dfc8e1a945f9f00776ca3936524432af105b95ff4ceeffaa6d7f7330a7c`。

只基于已验证的M2-R1依赖层增量构建API，无安装依赖；旧API/PG/Nginx归档及历史证据均保留。镜像实际校验记录：[release.json](artifacts/m2-r2/20261102-124439-933d83ab28e1/release.json)。

### 真实 Web 浏览器

通过本机现有 Edge 156 的调试接口恢复了实际浏览器执行。CUA / Node REPL内核仍曾报 `failed to write kernel assets ... os error 3`，没有将其故障伪装成浏览器通过。

实际地址：`http://127.0.0.1:5188/login`。专用Vite配置保持API路径 `/api/v1`，通过证书验证开启的本机代理访问现有 `https://lensflow.icu`；修复了验收配置中重复拼接 `/api/v1` 的问题，未改变产品API客户端。

已验证：默认SMS表单；手动密码入口；注册页面；1440/390px深浅主题；无横向溢出；拦截网络失败后的手机号保留及按钮恢复；真实HTTPS API匿名me=401；无未捕获页面异常。

网络失败场景是在浏览器发出请求前拦截，**不是一次真实SMS发送失败**。未登录、未注入JWT、未建客户；会话恢复/注销仍待真实身份完成后补验。证据：[浏览器结果](docs/handoff/m2-r2-evidence/web-browser/result.json)。

![390px浅色登录页](docs/handoff/m2-r2-evidence/web-browser/390-light-sms.png)

![390px深色登录页](docs/handoff/m2-r2-evidence/web-browser/390-dark-sms.png)

### 微信与鸿蒙

微信DevTools通过官方CLI恢复自动化连接，实际确认 AppID=`wx17b8a71f38932e97`，基础库3.17.6，当前仍mode=mock、wechatPhoneEnabled=false、consentApproved=false。未调用 code2session、stable_token 或 getuserphonenumber。前次9482端口ECONNREFUSED与恢复结果均保留。

用户确认合法request域名和手机号能力已配置；本轮尚未通过官方平台请求或控制台证据独立验证。已准备一次性原生wx.login→私密服务端code2session→试点主体摘要工具，缺少当前批准时拒绝执行。手机扫码及getPhoneNumber确认必须由用户亲自操作，不伪造事件、不把DevTools模拟结果计为真机。

同一手机号先通过微信首次注册客户，再通过Web短信登录，应返回同一User ID。只有一个受控真实参与者，不能声称完成两个不同真实客户之间的全部隔离验收。

HarmonyOS：用户明确本轮暂时跳过校验，保持 NOT_VERIFIED。本轮未改签名、启动模拟器、安装真机或修改HarmonyOS代码。

## 待批准的具体执行

见 [PILOT_APPROVAL.md](deploy/m2-r2/PILOT_APPROVAL.md)。包括一个新API镜像、现有Project的API出站网络、私密配置、真实供应商调用次数/费用边界、普通客户创建及一条自有测试预约。**新窗口和授权凭据尚未安装；本轮SSH连接次数=0。**

现有API的isolated网络不能直接承担外部HTTPS供应商访问。新overlay仅将API连接本Project已有edge，保留数据库isolated，不增加宿主端口；实际服务器edge归属和资源准入仍需在获准连接内重新核验。

原Compose、R1 override、JWT、已有Pepper、PG/Volume均须保留。若已有身份但缺失Pepper，停止；不迁移、不回滚旧Auth、不以管理员冒充客户、不重新运行完整S1验收。Web公网发布仍为独立申请。

## 验收状态

| 项目 | 当前状态 |
|---|---|
| 新试点保护与本地工具 | CODE_COMPLETE / TEST_VERIFIED；远端操作实际效果NOT_VERIFIED |
| 真实PG16累计额度、并发与重启 | REAL_POSTGRES_VERIFIED |
| 真实Aliyun签名/模板审核状态 | VERIFIED_READ_ONLY，仅3次查询 |
| 新API本机镜像、归档、源码身份 | LOCAL_IMAGE_VERIFIED |
| Web实际渲染/响应式/网络失败恢复 | REAL_BROWSER_UI_VERIFIED |
| 本轮Staging升级 | REMOTE_DEPLOYMENT_AUTHORIZATION_REQUIRED / NOT_VERIFIED |
| 真实SMS实收、OTP登录与注销 | NOT_VERIFIED，SendSms=0 |
| 微信原生手机号授权、首次注册与恢复 | NOT_VERIFIED |
| 两端同一客户业务数据读回 | NOT_VERIFIED |
| 真实平台整体闭环 | PLATFORM_INTEGRATION_NOT_VERIFIED |
| HarmonyOS真机 | NOT_VERIFIED / USER_DEFERRED |
| 新Web公网发布 | NOT_DEPLOYED |

密钥已按当前Windows用户DPAPI加密保存在仓库外，参与手机号也单独加密保存。密钥不写入文档、代码、前端环境变量或测试输出。由于密钥曾直接发送到聊天，建议联调后轮换，并使用安全配置入口交付后续密钥。
