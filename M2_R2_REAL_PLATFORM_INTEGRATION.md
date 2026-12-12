# LensFlow M2-R2 · 真实平台联调记录

更新：2026-11-02。阶段：**本轮核心完成标准已达到：真实微信手机号授权注册与真实Web短信登录落到同一普通客户User ID 5，并读回同一自有预约2。受限Staging已部署；Web公网发布与HarmonyOS真机仍未执行。**

本轮准确批准与封存plan SHA256为 `9ba6be7906f2a8caf33eb4e8fec5558449566e4b35040b45900124a77dc90a3a`。批准时的本报告原文已另存 `docs/handoff/m2-r2-evidence/pilot-01/approved-readiness-snapshot.md`，SHA与计划绑定值一致；原plan、grant和连接证据保持原样。本节及后续状态为执行后的更新，不能用报告更新扩展原授权。

## 当前实际服务器结果

- 新API容器：`85ccdf46a05bc280c1efbae450e6261206a7737e2f948db8096019e0ba9813e8`。
- 实际服务器Image ID：`sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069`，匹配归档config digest；Source仍为下文的933d83ab28e1版本。
- 固定指纹的单次新SSH已完成并关闭，预算1/1已使用，无重连；完整事件见 [执行结果](docs/handoff/m2-r2-evidence/pilot-01/result.json)。
- 已核验上传SHA、导入镜像、真实e1备份、仅API重建、原Project proxy检查/reload、两入口健康及有限资源观察。数据库仍为 `e1a3b5c7d989`，**migrationExecuted=false**；PG/proxy容器和原配置/Volume保持不变。
- 新私密e1备份135,463 bytes，SHA256 `230b905d1944811d231324513e47a3cbab2192c14e913baca8e5434ecedbe0fc`，服务器专属发布目录内保留，未下载客户数据。
- 公网 `https://lensflow.icu/health` 和 `/ready` =200；匿名 `/api/v1/auth/me` =401。本机接受页为 `http://127.0.0.1:5188/login`，未发布Web静态产物。
- API内存样本94.09–107.7MiB / 768MiB；CPU样本0.14%–47.85%，多数≤0.64%；PIDs 6–7。观察结束宿主可用内存13.04GiB、盘42.83GiB。仅约60秒观察，不代表长期容量验收。
- 授权起始北京时间11月2日21:39:37，截止**11月3日01:39:37**。到时试点门禁关闭新SMS/微信认证；不自动延长、不换ID补额度。

## 真实平台闭环与问题处理

1. 原生wx.login产生的新code已通过真实code2session，本次主体摘要私密保存；没有伪造微信凭证，也未将AppSecret交给JS客户端。
2. 小程序已切到真实HTTPS、wechatPhoneEnabled=true及已批准的试点说明；typecheck/build通过，官方CLI生成了私密真机预览码。旧“Mock/开关关闭”的准备状态仅是历史基线。
3. 用户真机扫码首次手机号授权后曾显示“登录结果未知，凭证可能已消费”。初次失败截图已保留，未自动重试。用户重扫更新预览后确认身份登录正常，并亲自完成微信手机号授权、客户注册及进入订单页。首次失败的具体触发原因未捕获，不能把随后成功归因为已定位并修复某一网络配置。
4. 独立诊断已真实验证：DevTools原生wx.request的health=200、匿名me=401；原生身份恢复得到HTTP409/WECHAT_PHONE_AUTH_REQUIRED，符合尚未绑定身份的状态。两个认证POST空输入均快速422，在调用供应商前拒绝。桌面TLS证书验证通过、SAN匹配，但这些结果不能替代手机端网络验证。
5. 为手机定位问题补充了域名/TLS/超时/DNS/中断的白名单错误分类，不保存原始errMsg、完整URL或凭据，不放松urlCheck或证书验证。相关客户端5套测试151 passed（合成传输），typecheck/build与三个变更文件ESLint通过。真机随后正常，具体机型/OS版本和成功界面截图未额外采集。
6. 手机注册完成后，DevTools使用新的真实wx.login恢复客户，独立me核验为 **User ID 5 / client**。订单列表正常为空；读取其他客户订单1返回 **403**。通过正常客户API最多创建的联调预约为 **ID 2 / client_id 5 / pending**，本人详情与分页列表均读回成功；没有确认拍摄、生成订单或正式交付。
7. Web实际观测到 **1次** SMS提交202/accepted，用户确认真实收信、亲自在页面输入OTP。短信登录200返回 **User ID 5 / client**，本人预约列表200包含 **ID 2**。Ctrl+R整页刷新后me=200且仍为客户5；退出=200，验收代理对退出前的同一枚Token检查得到 **401**。未伪造会话、未使用管理员、未读OTP请求体，Token只在正常浏览器和验收进程内存中使用，不进入证据文件。
8. 微信DevTools真实客户Token退出后401；使用新的原生wx.login重新登录仍为客户5，并继续读取预约2。保存了DevTools原生渲染的真实后端预约截图，**不是手机截图或Mock页面**。收尾已清除操作员DevTools会话，不注销用户手机上的独立会话。
9. 独立可见Edge验收窗口启动被自动审批拒绝，返回blocked by policy且未给细分原因；没有绕过。SMS浏览器交互由用户在电脑手动完成，并由本机Vite HTTPS代理记录真实上游响应元数据；该浏览器的具体版本未采集。此前Edge156自动化只用于布局/UI场景，不冒充此次短信登录的全自动浏览器操作。

最新证据：[总体真实验收](docs/handoff/m2-r2-evidence/real-platform-acceptance.json)、[Web真实响应](docs/handoff/m2-r2-evidence/web-real-auth-events.json)、[微信客户业务](docs/handoff/m2-r2-evidence/wechat-real-customer-business.json)、[微信注销](docs/handoff/m2-r2-evidence/wechat-real-logout.json)、[预约截图](docs/handoff/m2-r2-evidence/wechat-real-bookings.png)、[部署状态](docs/handoff/m2-r2-evidence/live-state.json)。

## 本轮已执行

### 阿里云真实账户只读审核核验

使用用户私密凭据对固定签名和两个模板执行3次 HTTPS 元数据查询，没有 SendSms 调用、充值或套餐购买。

| 查询 | 实际结果 | 说明 |
|---|---|---|
| GetSmsSign / 时隙摄影工作室 | Code=OK，SignStatus=1 | 签名已审核通过 |
| GetSmsTemplate / SMS_512571445 | Code=OK，TemplateStatus=1，TemplateType=0 | 注册验证码，代入6位数字并包含签名共51字符 |
| GetSmsTemplate / SMS_512641429 | Code=OK，TemplateStatus=1，TemplateType=0 | 登录验证码，代入后共49字符 |

登录模板 RelatedSignName 实际为“珠海市香洲区时隙摄影”，不同于拟发送签名。未擅自换签名；本次已通过一次真实登录短信受理、用户实收和OTP登录验证该组合在本次调用可用。注册模板仅核对审核状态，未为重复手机号另发注册短信。实际计费账单/套餐余额未查询，不能把公开价估算写成实际账单。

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
| frontend认证回归：基础 `vite.config.ts`，6个Auth相关文件 | 29 passed，23.85s | 不是设计系统专用配置；最初使用专用配置未找到Auth测试，已改用正确配置执行 |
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

上述网络失败场景是在浏览器发出请求前拦截，**不是一次真实SMS发送失败**；这一初始渲染阶段未登录或注入JWT。后续用户在电脑通过真实SMS完成登录/业务读取/服务端恢复/注销，元数据证据与渲染证据分开保存。证据：[初始浏览器UI](docs/handoff/m2-r2-evidence/web-browser/result.json)、[真实Web认证](docs/handoff/m2-r2-evidence/web-real-auth-events.json)。

![390px浅色登录页](docs/handoff/m2-r2-evidence/web-browser/390-light-sms.png)

![390px深色登录页](docs/handoff/m2-r2-evidence/web-browser/390-dark-sms.png)

### 微信与鸿蒙

微信DevTools通过官方CLI恢复自动化连接，实际确认 AppID=`wx17b8a71f38932e97`、基础库3.17.6。批准前的基线为mode=mock、wechatPhoneEnabled=false、consentApproved=false；批准后已实际确认production/true/true，并完成真实code2session。前次9482端口ECONNREFUSED、恢复与启用后的观察分别保留。

用户确认合法request域名和手机号能力已配置；DevTools官方原生请求和身份兑换已验证，手机端合法域名/证书/链路仍待具体错误分类确认，不能从DevTools成功推断手机成功。原生wx.login→私密服务端code2session→试点主体摘要工具已在本轮准确授权后执行一次，之前缺少批准时曾拒绝执行。手机扫码及getPhoneNumber确认由用户亲自操作，不伪造事件、不把DevTools模拟结果计为真机。

同一手机号先通过微信首次注册客户，再通过Web短信登录，**已实际返回同一User ID 5**。只有一个受控真实参与者，订单1的403为该真实客户访问原有他人合成订单的拒绝证明；不能声称完成两个不同真实客户之间的全部隔离验收。

HarmonyOS：用户明确本轮暂时跳过校验，保持 NOT_VERIFIED。本轮未改签名、启动模拟器、安装真机或修改HarmonyOS代码。

## 已批准的具体执行及原边界

见 [PILOT_APPROVAL.md](deploy/m2-r2/PILOT_APPROVAL.md)。包括一个新API镜像、现有Project的API出站网络、私密配置、真实供应商调用次数/费用边界、普通客户创建及一条自有测试预约。**用户已明确批准，且确认微信现有免费额度足够2次；授权已安装，本轮SSH连接1/1已使用并关闭。**

原API的isolated网络不能直接承担外部HTTPS供应商访问。新overlay已仅将API连接本Project已有edge，保留数据库isolated，不增加宿主端口；服务器edge归属、原服务和资源准入已在本轮获准连接内核验。

原Compose、R1 override、JWT、已有Pepper、PG/Volume均须保留。若已有身份但缺失Pepper，停止；不迁移、不回滚旧Auth、不以管理员冒充客户、不重新运行完整S1验收。Web公网发布仍为独立申请。

## 验收状态

| 项目 | 当前状态 |
|---|---|
| 新试点保护与本地工具 | CODE_COMPLETE / TEST_VERIFIED；真实部署成功路径通过，异常止损为单元门禁验证 |
| 真实PG16累计额度、并发与重启 | REAL_POSTGRES_VERIFIED |
| 真实Aliyun签名/模板审核状态 | VERIFIED_READ_ONLY，仅3次查询 |
| 新API本机镜像、归档、源码身份 | LOCAL_IMAGE_VERIFIED |
| Web实际渲染/响应式/网络失败恢复 | REAL_BROWSER_UI_VERIFIED |
| 本轮Staging升级 | DEPLOYED / M2_R2_BOUNDED_PILOT_ACTIVE |
| 真实SMS实收、OTP登录与注销 | PLATFORM_INTEGRATION_VERIFIED，观测1次受理，实收/登录/恢复/同Token注销401通过 |
| 微信原生code2session | REAL_VERIFIED，原生身份恢复返回需要首次手机号授权 |
| 微信真机手机号授权、首次注册 | REAL_MOBILE_USER_CONFIRMED；服务器同微信身份客户5读回佐证 |
| 微信身份恢复/退出/业务读回 | PLATFORM_INTEGRATION_VERIFIED；原生DevTools连接真实平台和HTTPS API |
| 两端同一客户业务数据读回 | VERIFIED，User 5 / client / 预约2；订单列表为空 |
| 本轮核心真实平台闭环 | PLATFORM_INTEGRATION_VERIFIED，单个受控真实客户范围 |
| HarmonyOS真机 | NOT_VERIFIED / USER_DEFERRED |
| 新Web公网发布 | NOT_DEPLOYED |

## 独立前端发布成果与尚未验证事项

已生成新的前端候选包并逐成员读回校验，Source `76c3b8185f6aab8a8c5331ca8a342f406a80565b555d8ef007415eb3ffb1405b`；静态包SHA `d949c6cf07facd8d81d02f0fee87921c0f63cfdacaf7d978b58c747e1bd44edc`，4,843,520 bytes。TypeScript/Vite构建和Lint通过，实际密钥及参与手机号扫描为0，本机验收观测模块未进入正式包。见 [独立前端发布申请](deploy/m2-r2/WEB_FRONTEND_PUBLICATION_REQUEST.md)。没有上传或发布该包；准确公网静态目录归属与旧静态回退版本仍需独立只读核查，不能猜路径覆盖。

继续保持NOT_VERIFIED：HarmonyOS真机（用户跳过）、第二个真实客户隔离、真实手机主动拒绝授权、真实客户照片/选片/正式交付、公网新版Web与小程序正式发布、长期稳定性和实际短信账单。SMS独立首次注册未实发，避免对已由微信建立的同号客户重复注册。首次手机网络故障根因未捕获，后续已正常；没有通过关TLS或urlCheck规避。

当前API必须保留三层配置：原Compose、R1 override和R2的 `compose.private-pilot.json`。**该私密overlay现已保存真实身份所用的稳定Pepper，不得删除或重新随机生成。** 扩大白名单、延长窗口、公开发布或更换Provider凭据都不在本轮自动执行范围。

## 真实调用摘录（隐去凭据）

Base URL：`https://lensflow.icu/api/v1`。以下只列核验字段，不替代既有完整Schema；手机号、OTP、微信code、proof和JWT不进入报告。

| 方法与路径 | 输入 / 鉴权 | 本轮真实结果与证据 |
|---|---|---|
| POST `/auth/sms/codes` | 未认证；`phone=<本人+86手机号>`、`purpose=login` | 202、delivery_status=accepted；用户实收，1次观测 |
| POST `/auth/login` | `phone`、`challenge_id`、用户在页面输入的6位`code` | 200；user.id=5、role=client；JWT不保留在证据 |
| GET `/auth/me` | 当前客户Bearer JWT | 整页刷新后200，id=5、role=client |
| GET `/bookings` | 当前客户Bearer JWT | 200；包含id=2、client_id=5、status=pending |
| GET `/orders`、`/customer/orders` | 当前客户Bearer JWT | 成功，当前列表为空；不伪造正式订单 |
| GET `/customer/orders/1` | 当前真实客户Bearer JWT | 403；不能读取原有其他客户订单 |
| POST `/auth/logout` | 当前客户Bearer JWT，无业务请求体 | Web 200；随后同一旧JWT访问me=401 |
| POST `/auth/wechat/login` | 新的原生`wx.login`返回值作为`login_code` | 绑定前409/WECHAT_PHONE_AUTH_REQUIRED；注册后恢复客户5成功，独立me核验通过 |
| POST `/auth/wechat/phone-login` | `phone_code=<用户原生授权code>`、`login_code=<独立的新wx.login code>` | 用户真机完成首次授权，后续同微信身份已读回真实客户5；未保存手机请求凭据或原始包 |
| POST `/auth/wechat/register` | `proof_token`、用户称呼`name`、`accept_terms=true`、`consent_version=client-account-v1` | 用户真机确认创建账号并进入订单页；后续身份和统一手机号映射读回佐证成功 |
| POST `/bookings` | 普通客户Bearer；固定Idempotency-Key；shoot_type=M2-R2联调验证，note明确仅作本人验收 | 创建唯一联调预约2并读回；没有拍摄确认、支付或正式交付 |

微信手机号/注册阶段由真机操作确认及后续服务端绑定读回佐证，不伪称已采集真机逐包HTTP日志。其请求格式来自当前 `backend/app/schemas/wechat_auth.py` 和既有小程序服务；请求状态码的原始逐包证据未采集。微信退出/新原生code登录验证为DevTools真实网络路径，不是虚拟getPhoneNumber事件。

## 修改文件范围

- 后端：`backend/app/core/config.py`、`auth_staging.py`，新增`auth_pilot.py`；`backend/app/services/sms_auth.py`、`wechat_auth.py`，新增`services/auth_pilot.py`；`backend/.env.example`及两组试点测试。业务表、图像算法、迁移和全局UI未改。
- 主项目本机验收：`frontend/vite.m2-r2.config.ts`；`scripts/m2_r2`下的安全配置、候选构建、PG额度验证、Compose校验、原生身份/网页验收和单次SSH工具；`deploy/m2-r2`的Dockerfile、试点范围、封存plan及前端独立发布申请。验收观测模块仅在本机代理读取受控客户5的真实响应元数据，未读OTP请求体、不写Token/姓名/手机号，退出后的JWT只作一次只读401检查，随后释放进程内存引用。**收尾已移除本机观测钩子，保留普通HTTPS代理和既有证据，不继续采集后续登录。**
- 微信：`miniprogram/config/env.ts`、`account-consent.ts`、`services/http.ts`、`services/wechat-phone.ts`；新增`tests/unit/m2-network-errors.test.ts`和`docs/handoff/WECHAT_M2_R2_REAL_PLATFORM.md`。JS由既有构建生成；没有新增依赖。
- HarmonyOS：按用户指示未修改、未验机。
- 报告/产物：本文件、`docs/handoff/m2-r2-evidence`、独立的`artifacts/m2-r2`。没有reset/clean/commit/push，没有覆盖旧R1/S1归档，没有重新启动完整S1业务栈。

密钥已按当前Windows用户DPAPI加密保存在仓库外，参与手机号也单独加密保存。密钥不写入文档、代码、前端环境变量或测试输出。由于密钥曾直接发送到聊天，建议联调后轮换，并使用安全配置入口交付后续密钥。
