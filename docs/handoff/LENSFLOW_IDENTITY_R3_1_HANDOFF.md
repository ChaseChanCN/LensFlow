# LensFlow — Identity Foundation & R3.1 阶段交接

交接时间：2026-11-09，Asia/Shanghai。**续接更新：用户已恢复任务，第 11 节 A 的本地交付收尾已完成，详见第 13 节及 [本地收尾报告](LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md)。正式工作台仍为 R2；真实触屏、外部服务与云端验收不在本地通过范围。**

暂停时用户要求：先暂停并生成阶段交接，供其他 agent 续接。随后用户明确要求“根据交接文档，完成上一个 agent 未完成的任务”，本次依第 11 节 A 完成本地证据与交付收尾；没有扩大到真实发信或云端操作。

## 1. 续接入口与工作区保护

- 主项目：`C:/Users/Chase/Desktop/LensFlow`。
- 分支：`design-system`；HEAD：`02eeb17bf3e7c35be9486bf84e0d854098450e81`，本轮未提交、推送或部署。
- 用户完整任务：`C:/Users/Chase/.codex/attachments/0e6efc81-9bf7-4eeb-a553-4f71de70a66b/已粘贴的文本.txt`。
- 正式工作台：`/dashboard`，仍为 R2。候选：`/dev/dashboard-r3`，仍为 R3.1。本轮没有新建 R4，也没有切换正式工作台。
- 工作树开始已有约 3021 条未提交状态；**不能把全部 Git diff 当成本轮修改**。不执行整仓 stash/reset/clean、强制 checkout、盲目复制、未经授权的 commit/push、删除其他 worktree。
- 总恢复目录：`C:/Users/Chase/LensFlow-Recovery/20261108-identity-r3-1`。目标文件改动前副本、数据库备份、恢复演练及测试日志都保留在此处。
- 必读旧文档：`docs/ux/LENSFLOW_EMERGENCY_RECOVERY.md`、`docs/ux/LENSFLOW_DASHBOARD_REFINEMENT_R2.md`、`docs/ux/LENSFLOW_DASHBOARD_COMPOSITION_R3.md`、`docs/ux/LENSFLOW_DASHBOARD_R3_1_ROLE_AWARE.md`、现有认证交接文档。它们描述较早阶段，服务端口、旧账户入口及“本轮未改认证”等语句不能套用到当前阶段。以本文和现场核验为准。

## 2. 当前结论与验证等级

| 标记 | 本阶段结论 |
| --- | --- |
| IMPLEMENTED_LOCAL | 手机号基础账户、统一密码登录、验证邮箱绑定、独立摄影能力与预约资格、服务端鉴权及 R3.1 接入已实现。 |
| TEST_VERIFIED | 最终后端两组共 362 项通过；最终前端两组共 165 项通过；类型检查、Vite Build、当前 Oxlint 和受影响 Python Ruff 通过。 |
| BROWSER_VERIFIED | 指定三个身份实际密码登录；管理员双身份/非摄影能力、摄影师编辑与返回、平台独立工作区、主题和断点、活动范围/错误重试等已验证，详见后文。 |
| PHONE_VERIFIED | **未达到**。本地四个账号均为 controlled_fixture，不能说真实手机号已验证。 |
| COMPANY_APPROVED | **本地测试环境成立**：时隙摄影经真实 API 申请与平台审核后 approved；不代表云端状态。 |
| R3_1_VERIFIED | 已完成第 13 节本地收尾与列出的 React/API 场景；真实触屏及外部平台仍未验证，不能据此宣布正式发布或所有平台验收完成。 |
| REMOTE_NOT_DEPLOYED | 没有 SSH、ECS 数据清理、远程迁移或发布。 |
| NOT_VERIFIED | 真实 SMS/SMTP 送达、真实微信设备与 HarmonyOS、在线 PostgreSQL、云端最终身份状态等未验证。 |

## 3. 最终身份与权限模型

服务端保持兼容的 User.role 与 CompanyMembership，不按手机号、昵称或前端参数赋权。

| 产品身份 | 当前实现 | 权限边界 |
| --- | --- | --- |
| Platform Admin | 兼容 User.role=`admin`；受控 CLI 提升已存在、可信手机号、无公司成员身份的基础账户。 | 默认无公司订单、照片、成员权限；独立 `/platform/companies`，不是全租户摄影工作台。公开注册不能提升。 |
| Company Admin | active membership.role=`company_admin`。 | 经营本公司、确认预约、管理成员；默认 `is_photographer=false`、`is_bookable=false`。 |
| Photographer | active membership.role=`photographer`，摄影能力有效。 | 只处理已授权/本人负责的摄影业务；不能审批成员或公司。 |
| 兼容 staff | 保留旧角色与只读/拒绝策略。 | 本轮未继续扩展 staff 正式工作台；不是本轮三身份正式验收对象。 |

管理角色、摄影能力 `is_photographer`、客户可预约资格 `is_bookable` 相互独立。管理员开启摄影能力保留 company_admin；不具备摄影能力时不能开预约资格；关闭摄影能力同时关闭预约资格。客户目录要求公司 approved、成员 active、摄影能力有效、bookable=true。

本轮还补齐照片、注释、选片、修图、交付等写入入口的能力校验。平台管理员没有自动影像越权。历史 NULL-company 订单保留原有本人访问边界，不迁入公司、不成为公司默认焦点。

### 管理员 UI 开关：暂停前已完成

为检查非摄影管理员，曾通过本地 API 关闭账号 #2 摄影能力：页面不再展示个人创作焦点，订单动作变为“查看订单”，成员管理仍可用，可预约开关禁用。

随后用户在本聊天明确同意“允许在本地测试账号上开启并保存”。已经在实际 5173 成员界面点击“兼任摄影师”标签并保存，页面出现保存成功状态；摄影能力 checked、管理身份保留、客户预约仍 unchecked。返回 R3.1 后恢复当前公司订单 #2 辅助创作焦点。

自动化直接对隐藏 input 调用 check/press 失败，改用可见标签点击成功；不要将工具定位失败误写为功能失败，也不要在未确认时改写 Checkbox。证据：`company-members-capability-enabled.jpg`、`company-admin-ui-enabled-1440-light.jpg`。

## 4. 注册、统一登录、手机号来源与邮箱

- Web `/auth/business/register`：手机 OTP + 必需密码，创建 role=client 基础账户。创建/加入公司是后续独立申请，不能跳过审核。
- C 端 `/auth/register` 保持兼容短信注册；邮箱单独注册返回拒绝。公开请求不能选择管理员/摄影师。
- `/auth/login` 统一解析手机号或有效验证邮箱，同账户返回相同 User ID。旧 User.email 不等于已验证邮箱，不据此创建或认领账户。
- `PhoneIdentity.verification_method` 记录 sms、wechat_phone、trusted_migration、controlled_fixture；fixture 仅 APP_ENV=test 接受，不能带入 development/staging/production 充当可信验证。SMS challenge 自身也记录来源，切换 provider 后不能把 mock challenge 当真实 SMS 消费。
- JWT 撤销及 Unified Auth 兼容保留；基础 client 可以进入公司申请流程。公司申请后采用同 User ID 的服务端角色，前端更新授权上下文而不制造第二账号或随意换 Token。
- Web 面向用户的“关联旧账号/旧账户迁移”入口已移除；底层兼容 API 未盲删，微信、手机号、邮箱的正常身份绑定保留。

### SMS

`sms_real_send_allowlist` 是服务端受控配置；本轮指定三个号码的白名单在 facade 和最终 Aliyun provider 边界均强制检查。频率、每日/IP 限制、过期、错误尝试和一次消费保留；非白名单提示不泄漏账号存在性。客户端不持有完整名单。

当前本地短信关闭，**没有真实短信发送证据**。不能将 mock 测试通过写成供应商送达。

### 登录邮箱

新增 EmailIdentity、EmailVerificationChallenge、EmailRateBucket，以及 GET `/auth/email`、POST `/auth/email/codes`、POST `/auth/email/verify`、DELETE `/auth/email`。

添加/更换/解绑要求当前密码重新认证、可信手机号、唯一邮箱和有期限的一次性所有权证明；包含持久配额、尝试次数、重放防护、并发唯一性与审计。绑定/验证 challenge 与当前用户及原绑定身份关联，避免旧验证码覆盖新绑定。

SMTP 默认关闭；安全连接、有限超时，不自动重试不确定发送。mock 仅测试。隔离测试已证明手机号/验证邮箱同 User ID、未验证邮箱拒绝、到期/重放/争用及 fixture 信任边界。当前浏览器账户安全页明确显示“邮箱验证服务尚未开通”，发送按钮禁用，未伪造 verified。真实 SMTP 送达与完整 UI 验证流程 **NOT_VERIFIED**。

## 5. 数据迁移、备份与本地重置

迁移：`backend/alembic/versions/f3c4a7b9d10e_identity_foundation.py`，前序 `f2b4c6d8e090`。

新增会员摄影能力、手机号/SMS challenge 来源、邮箱身份/验证/配额表与约束。回填：原 active photographer 具有摄影能力；公司管理员默认 false 且关闭预约；staff=false；旧手机号记 trusted_migration；旧 SMS challenge 记 sms。

迁移降级遇到已绑定邮箱、controlled_fixture 手机身份或 SMS challenge 会拒绝，防止身份/来源丢失。本阶段专项测试找出“SMS challenge 来源降级丢失”缺口并补齐，相关测试已经通过。

### 已执行的本地重置

仅作用于已核实 owned `.demo/data/lensflow.sqlite`。删除前完整备份、一致性复制、恢复演练和表计数均保留。没有删除持久化卷、重建整个 schema 或处理未知 DB。旧 JWT 签名 key 在用户 ID 复用前轮换，使旧会话失效；媒体文件保留。

关键位置：

- 重置前备份：`C:/Users/Chase/LensFlow-Recovery/20261108-identity-r3-1/reset-20261109-130823`。
- 初始资料：`backup-manifest.json`、`backup-restore-verification.json`、`restore-rehearsal/lensflow-online.sqlite`。
- 重置结果：`latest-reset.json`、`latest-reset-rehearsal.json`。
- 原有表数：users=2、phone_identities=0、companies=0、bookings=1、orders=1、photos=7、analysis_results=7、order_timelines=2、photo_edit_drafts=2、todo_items=1。
- 重置刚结束：users=3、phone_identities=3、公司/预约/订单为空，后续再通过真实业务 API 建立验收数据。`latest-reset.json` 的 company_workflow=not yet applied 是重置时刻，不代表当前。
- 随机凭据保存在 `.demo/data/identity-accounts.dpapi`，绑定当前 Windows 用户，不能打印到报告、日志、聊天或 Git。曾有仓库外临时明文文件 `reset-api-local.json`，现已删除并确认不存在；不能声称从未出现过。

恢复方法先在隔离副本演练。若需要恢复活动库，先停止准确识别的本地后端、保留当前状态、复核恢复路径及 JWT/身份关联，不能直接覆盖正在运行的库。**不要重新运行 reset 脚本**来继续验收。

### 迁移验证

外部脚本 `runtime/verify_migration_final.py` 已再次完成：新 SQLite 与原备份恢复副本 up→down→up、外键/完整性、回填约束、旧表计数保持、绑定身份降级保护、原备份 hash 不变。PostgreSQL 仅 offline DDL 编译，没有连接在线 PostgreSQL。独立测试另验证 fixture SMS 的降级保护。

证据：`migration-final-verification.json`、`final-migration.log`、`final-identity-tenant-tests.log`。

## 6. 暂停时本地账号和业务现场

以下全部为 **controlled_fixture; NOT PHONE_VERIFIED**，不是正式运营用户。手机号只在受控配置/初始化中使用，不作为永久角色判断。

| 号码脱敏 | User ID | 当前身份 | 公司/能力 |
| --- | --- | --- | --- |
| 158****2836 | 1 | 平台管理员 | 无 membership；不拥有公司订单/照片。 |
| 134****2836 | 2 | 公司管理员 | 时隙摄影 #1，active，摄影能力 true，bookable=false。已完成 UI 主动开启。 |
| 159****6554 | 3 | 摄影师 | 时隙摄影 #1，active，摄影能力 true，bookable=true。 |
| 138****1234 | 4 | 附加 C 端验收客户 | 额外隔离 fixture，用于真实预约 API 流程，不是第四个正式 B 端身份。 |

时隙摄影：真实本地 API 走过申请 pending → 平台审核 approved → 创始人 active company_admin；摄影师申请加入 pending → 管理员激活。预约资格分别开/关验证过；管理员能力开启而 bookable=false 时客户目录只含 #3。

后续通过真实 HTTP 完成：

- 创建 3 笔本地预约，包括指定摄影师与跳过意向摄影师。
- 预约 #1、#2 确认建立订单 #1、#2，分别归摄影师 #3 和管理员 #2。
- 订单经合法状态推进、JPEG fixture 上传、分析结果读取到 WAITING_REVIEW。照片分别 #1、#2。没有伪造/回填历史日期。
- 预约 #3 仍 pending，**暂停前浏览器停在其详情页，没有点击确认或建立额外订单**。
- 当前表数：users=4、phone_identities=4、email_identities=0、companies=1、memberships=2、bookings=3、orders=2、photos=2、order_timelines=6、photo_renditions=0。
- 两订单 company_id=1，没有用历史 NULL-company 订单填充当前工作台。完整性 ok、外键错误 0。
- 真实 API 验证平台订单列表为空、订单对象 GET=403，摄影师成员列表=403。跨公司拒绝及 C 目录其他归属拒绝由租户测试覆盖。

可审查报告：`company-workflow.json`、`business-workflow.json`、`paused-local-state.json`。报告已复制至本目录 `identity-r3-1-evidence/`，不含密码/Token/验证码。

## 7. 实际服务映射与浏览器现场

以下 PID 只代表暂停时快照，重启后需重新识别，不能按旧 PID 盲目终止：

| 地址 | 暂停时监听 PID | 对应内容 |
| --- | --- | --- |
| `127.0.0.1:5173` | 17468 | 当前主树 Vite，代理已热加载至 8002；实际 React 页面已经验证使用新身份库。 |
| `127.0.0.1:8002` | 29172，启动父进程 22464 | 本轮 owned `.demo/data/lensflow.sqlite`；APP_ENV=test，短信/邮件/微信/通知关闭。wrapper 在总恢复目录 `runtime/`。 |
| `127.0.0.1:8001` | 11240，父进程 16172 | 前轮 R3 隔离服务保留，不能混作当前身份库。 |
| `127.0.0.1:5174` | 23388 | 本轮启动的额外预览，代理 8002；5173 已能使用，此服务可在用户恢复工作后按准确归属处理。 |

5173 的配置位于前轮恢复目录 `C:/Users/Chase/LensFlow-Recovery/20261108-dashboard-r3-1/runtime/vite.config.mjs`，修改前副本与 hash 保存在本轮恢复目录。之前终止 Vite 的命令被自动审批拒绝，未采用其他方式绕过；Vite 自身热加载解决代理映射。不要重试按端口/进程名杀服务。

8002 无自动 reload；最新 synthetic 保留名称处理晚于服务启动，下一位 agent 若要验证该特殊路径，应在获得继续指令后准确重启 owned 服务，不能把当前运行实例当成所有最后源码均已重载。普通三身份登录/授权是在当前运行服务真实验证。

`scripts/prepare_local_demo.py` 已识别 DPAPI 身份环境，只读核验 schema/FK/integrity，不自动迁移或重建；旧固定密码邮箱 seed 已停用。`demo_launcher.py` 不再打印账户密码。prepare 的逻辑数据库 hash 前后相同，见 `startup-readonly-check.json`；脚本语法已检查。没有在当前占用端口下再完整启动 launcher，以免制造重复服务。

### 浏览器控制状态

验收使用 Computer Use，真实 5173 React 应用和真实本地 API，通过实际登录表单，不注入 Token。

暂停时在公司管理员会话的 `/bookings/3?returnTo=%2Fdev%2Fdashboard-r3`。尝试保留浏览器标签时工具报告旧 tab 3 不属于当前会话，因此**不能保证该标签已保留**；没有重新打开或继续操作。临时 viewport 最后为 1440×1000，未成功执行 reset，续接时应通过当前已授权的浏览器 API 检查并恢复。原有用户远程站点标签未操作。Computer Use 本阶段已结束。

临时 `runtime/fail-timeline.flag` 已删除并确认不存在。没有遗留故意 503 开关。

## 8. R3.1 与浏览器验证结果

焦点候选只取当前公司、活动、已授权且本人负责/可编辑的订单，最多 6 个候选，复用 bounded 元数据队列和私有缩略图资源池。管理员待办优先、摄影项目辅助；摄影师创作优先；无资格/无照片回退任务布局。历史订单独立分组，本地重置无历史时不显示空历史模块。没有改造 LandingPage 或编辑器引擎。

| 项目 | 当前实测 |
| --- | --- |
| 三身份实际登录 | 平台、公司管理员、摄影师均通过手机号+现有密码表单实际登录。 |
| 平台隔离 | 进入 `/platform/companies`；抽屉只有平台公司审核；访问 `/dev/dashboard-r3` 回平台工作区，无摄影订单。 |
| 管理员双/单能力 | 关闭摄影能力隐藏编辑动作；管理仍可用。用户确认后 UI 开启保存，创作辅助区恢复，客户预约仍 false。 |
| 摄影师 | 本人订单 #1 主创作焦点，无成员管理/平台审核入口。 |
| 修图路由 | 真实 `/orders/1/photos/1/edit?from=order&returnTo=...` 加载 PhotoWorkbench、私有服务端预览、草稿状态及工具；返回订单再返回候选成功。没有发布交付或提交不可逆业务操作。 |
| 预约任务 | 管理员任务进入预约 #3 真实详情；分配目录仅出现可预约摄影师 #3，管理员不出现在此目录。暂停时没有确认预约。 |
| 空状态 | 在新库尚无订单/照片时已截图任务式回退与无活动说明；待预约阶段另有截图。不是伪造静态 HTML。 |
| 活动 | 本人 3 条、公司 6 条真实订单时间线事件；90 天/一年及范围切换。日期按钮点击与 ArrowLeft 可达（按周移到前一列），未创造空详情路由。 |
| 活动失败 | wrapper 强制 timeline=503 后显示“活动记录读取失败/重试”，移除开关并重试后恢复真实 3 条，不将失败写为 0。 |
| 导航/菜单 | 公司与平台抽屉、Escape 关闭与焦点返回；用户偏好/安全页；角色导航正确。 |
| 响应式 | 平台、管理员兼任/不兼任、摄影师检查 1440/1280/390，浅/深主题；本次记录 documentWidth=viewportWidth，私有缩略图成功加载。 |
| 光晕 | 真正指针输入检查资源卡左上、中央、右下：CSS 坐标随指针变化；离开后 active 标记清空。深色截图已保存。浅色多位置及触摸取消没有完整独立证据。 |

### 工作轨迹口径

仅聚合已读取、后端授权的订单 timeline。最多最近 30 个授权订单，按 Asia/Shanghai 日期。我的活动要求本人负责订单并 actor_id 匹配；公司活动排除 NULL-company 历史、可包含客户真实操作；平台不聚合所有公司。

不是全量审计系统，不代表完整经营活动。**没有**把登录、updated_at、草稿保存、照片编辑、成品生成推导成未记录事件；365 天零格不代表已知全量历史为零。界面保留读取数量与口径详情。

### 截图

所有截图位于 `docs/handoff/identity-r3-1-evidence/`。主要证据：

- `company-admin-ui-enabled-1440-light.jpg` / `...dark.jpg`：用户确认后实际 UI 启用的管理员双身份。
- `company-members-capability-enabled.jpg`：保存成功、兼任开启、预约仍关闭。
- `company-admin-no-photography-1440-light.jpg` 及 1280/390 深浅截图：非摄影管理员。
- `photographer-1440-light.jpg` 及 1280/390 深浅截图：摄影师创作优先。
- `platform-admin-1440-light.jpg` 及 1280/390 深浅截图：独立平台工作区。
- `photographer-editor-private-preview.jpg`：实际编辑器；`account-security-email-disabled.jpg`：邮件关闭的真实状态。
- `company-admin-empty-1440-light.png`、`company-admin-pending-1440-light.png`：空库和待预约阶段。
- `photographer-activity-retry-90days.jpg`、`company-activity-90days-light.jpg`、`glow-center-dark.jpg`、`glow-right-bottom-dark.jpg`。
- `identity-roles-contact-sheet.jpg` 便于总览；较晚的 UI 开启图片另看原图。

部分早期文件以 .png 命名，实际浏览器返回 JPEG，应以 `screenshot-manifest.json` 的 format 与真实文件为准。续接已更新为 61 图清单，记录真实尺寸、格式、SHA256、采集范围和视觉用途。`photographer-activity-api-failure.jpg` 已确认没有拍到错误区，不作为错误视觉证明；新的 `closeout-activity-error-visible.jpg` 已补齐。

本阶段没有重新制作旧 R3 与 R3.1 同尺寸前后对比；前轮图与比较仍在 `docs/ux/dashboard-r3-1-evidence/`。它们是旧合成数据，不等于本轮新身份/真实 API 数据。

## 9. 工程验证（最后已完成结果）

| 检查 | 结果/证据 |
| --- | --- |
| 后端主回归 | **256 passed**：auth、email、wechat、staging synthetic、orders、photos、deliveries、selections、photo capability、image export。`final-auth-business-tests.log`。 |
| 后端身份/租户 | **106 passed**：sms auth、registration security、unified auth、company tenancy、identity migration。`final-identity-tenant-tests.log`。 |
| 前端身份/工作台 | **79 passed / 9 files**：注册、登录、安全页、auth API、业务访问、R2/R3、工作轨迹。`final-frontend-all-identity.log`。 |
| 前端业务/影像 | **86 passed / 6 files**：BusinessRoute、useBusinessSession、CompanyManagement、CompanyStatus、Orders、PhotoEditor。`final-frontend-business-media.log`。 |
| TypeScript + Build | `npm run build` 通过，内含 `tsc -b && vite build`。`final-build.log`。 |
| 当前 Lint | `npm run lint`（Oxlint）退出 0，6 个现有警告：DarkroomVideoBackground、ParticlePortrait、Checkbox、AssetGrid。未靠关闭检查变绿。`final-lint.log`。 |
| Python Ruff | 已实际列出的受影响认证/公司/影像/迁移/测试/启动脚本检查通过。`final-ruff.log`。最后又补了迁移降级 guard，迁移与测试文件专项 Ruff 通过；需要最终证据整理时可只复核最终文件。 |
| Alembic | 隔离 SQLite fresh/restore up/down/up 与拒绝丢失身份的降级；PostgreSQL 仅 offline DDL。 |
| 本地完整性 | schema=f3c4a7b9d10e、integrity=ok、FK errors=0；暂停快照 `paused-local-state.json`。 |

前序失败日志存在，不应隐藏：旧邮箱注册/CLI测试假设已修正；迁移 SMS 来源降级保护已补齐。最终上述测试通过。不要把不同轮次重叠测试简单累加成更大的独立覆盖数。没有跑全仓所有测试。

已运行的主要命令（后端在 `backend/`，前端在 `frontend/`）：

```text
python -m pytest tests/test_auth.py tests/test_email_identity.py tests/test_wechat_auth.py tests/test_staging_synthetic_auth.py tests/test_orders.py tests/test_photos.py tests/test_deliveries.py tests/test_selections.py tests/test_photo_capability.py tests/test_image_export.py -q --tb=short
python -m pytest tests/test_sms_auth.py tests/test_registration_security.py tests/test_unified_auth_m2.py tests/test_company_tenancy.py tests/test_identity_migration.py -q --tb=short
npx vitest run --config vite.config.ts src/pages/auth/RegisterPage.test.tsx src/pages/auth/LoginPage.test.tsx src/pages/auth/AccountSecurityPage.test.tsx src/api/auth.test.ts src/api/businessAccess.test.ts src/pages/photographer/DashboardPage.test.tsx src/pages/photographer/DashboardR3Preview.test.tsx src/components/workspace/WorkActivity.test.tsx src/utils/workActivity.test.ts
npx vitest run --config vite.config.ts src/components/business/BusinessRoute.test.tsx src/components/business/useBusinessSession.test.tsx src/pages/business/CompanyManagement.test.tsx src/pages/business/CompanyStatusPage.test.tsx src/pages/photographer/OrdersPage.test.tsx src/pages/photographer/PhotoEditorPage.test.tsx
npm run build
npm run lint
```

第一组前端实际命中 9 文件 79 项。早期命令末尾误附了不存在的 `components/routing/BusinessRoute.test.tsx` 与 `components/workspace/useBusinessSession.test.tsx`，没有覆盖这两个路径；第二组使用真实 `components/business/` 路径，已补齐并通过。以上列出有效目标，避免下一位复制错误路径。

## 10. 修改文件范围

详见 `identity-r3-1-evidence/targeted-source-comparison.json`：它比较目标文件保存副本，**不是整仓改动归属证明**，也不涵盖所有新文件。

### 认证与身份

- `backend/app/api/v1/auth.py`、`email_identity.py`、`wechat_auth.py`；`backend/app/main.py` 路由接入。
- `backend/app/core/config.py`、`backend/app/deps.py`。
- `backend/app/models/company.py`、`sms_auth.py`、`email_identity.py`、`__init__.py`。
- `backend/app/schemas/auth.py`、`sms_auth.py`、`company.py`、`email_identity.py`。
- `backend/app/services/sms_auth.py`、`sms_provider.py`、`aliyun_sms.py`、`phone_identity_trust.py`、`email_identity.py`、`email_provider.py`、`wechat_auth.py`、`staging_synthetic_auth.py`、`schema_readiness.py`。
- `backend/scripts/create_admin.py`；新增迁移 `f3c4a7b9d10e_identity_foundation.py`。

### 公司及影像授权

- `backend/app/api/v1/companies.py`、`orders.py`、`photos.py`、`selections.py`、`retouch.py`、`deliveries.py`、`photo_renditions.py`。
- `backend/app/services/companies.py`、`tenancy.py`、`photo_access.py`、`photo_annotation.py`、`photo_renditions.py`。
- 上述影像文件只补能力与租户授权，不是重新开发 Orders/编辑器/图像引擎。

### 前端接入

- `frontend/src/api/auth.ts`、`business.ts`、`App.tsx`、`components/Layout.tsx`。
- `components/business/BusinessRoute.tsx`、`useBusinessSession.ts`。
- `pages/auth/RegisterPage.tsx`、`LoginPage.tsx`、新增 `AccountSecurityPage.tsx`；`pages/business/CompanyMembersPage.tsx`。
- `components/workspace/useR3Project.ts`、`DashboardOrderTask.tsx`、`OrderWorkItem.tsx`、`RecentRenditionSummary.tsx`；`pages/photographer/DashboardR3Preview.tsx`。
- R2 Dashboard、Orders、OrderDetail、Delivery 等仅必要能力入口同步与导航保护，没有重做构图；`utils/businessNavigation.ts` 保留返回上下文。
- 对应注册/认证/公司/租户/媒体/工作台测试，以及新增 email、photo capability、identity migration 测试。

### 本地保护与启动

- `scripts/reset_local_identity.py`：已执行过的 owned 本地重置/备份/DPAPI 工具，**不要重复运行**。
- `scripts/prepare_local_demo.py`、`scripts/demo_launcher.py`：保护现有手机号 fixture 环境、停用旧邮箱 seed、避免日志输出密码。
- 总恢复目录中的 acceptance_workflow、migration verifier、wrapper、DPAPI客户凭据只属于本地验收工具，不是生产部署脚本。

## 11. 暂停时的剩余工作与续接顺序（收尾结果见第 13 节）

用户明确要求暂停。下面是**交给续接 agent 的待办**，只有用户恢复后再执行。不要因为这份清单而自动部署、清库、发送验证码或扩大功能范围。

### A. 优先完成本地交付收尾

1. 读取本文件、用户原任务、现场 Git 状态和恢复快照，确认没有新的人工作业/其他 agent 冲突。不要重复已通过的完整大套测试，除非出现新修改或失败。
2. 更新 `screenshot-manifest.json`，视觉核对每张图，明确视口截图/全页截图；给活动失败提示补一张真正包含错误区域的图，使用 owned wrapper 的短时 flag 并在 finally 清理，避免遗留 503。
3. 通过当前 Computer Use API 重新取得当前本地标签；旧 tab 3 句柄失效。恢复临时 viewport。补必要的浅色光晕/触摸与详情提示证据；不通过注入事件冒充指针验收。
4. 补核“预约/订单/成品库/工作室状态”资源实际点击与返回，保留筛选/滚动；本次真实修图→订单→候选和预约详情路径已通过，避免重复创建订单或交付。
5. 核对最新能力变更后的 API 与 C 目录只读结果，成员 #2 仍 company_admin+photographer、bookable=false；#3 photographer+bookable=true。用户已明确批准本地 #2 摄影能力打开并保存，该动作已完成，不必再次开关。
6. 最终文件范围/测试命令/证据索引再审一次；当前 source comparison 与截图 manifest 不是全量归属清单。按实际验证范围更新 R3_1_VERIFIED，仍保持 R2 正式路由。
7. 如需重启检查最新 synthetic 特殊路径或 demo launcher，准确确认 owned PID/配置/数据库，不按端口盲杀；5173 自身已工作。额外 5174 可在准确归属且获继续授权后清理，不碰旧 8001。

### B. 需要真实外部条件的事项

- 真实 SMS：供应商受控配置、白名单号码持有人真实验证码交互；不能跳过 OTP、把 fixture 改为 sms 或打印验证码。
- SMTP：配置真实邮件服务后再验证实际收件/绑定/更换/解绑/同 User ID 登录；当前只有隔离安全测试与 provider-off UI 证据。
- 微信/HarmonyOS：现有后端兼容测试已通过；真实设备、官方原生手机号获取与完整预约 UI 未做，不要重写客户端界面。
- PostgreSQL：只有 offline DDL，在线备份恢复与迁移需单独的受控数据库环境。

### C. 云端独立任务

ECS 的数据库目标、当前 revision、数据清理、备份恢复、差异/影响/回退计划均未在本阶段远程实施；必须先准备可审查方案，再取得该环境明确批准。历史 SSH 预算不能复用。**REMOTE_NOT_DEPLOYED**。

R3.1 正式替换 R2 仍需用户视觉确认及明确后续指令。没有本地成功自动发布的授权。

## 12. 暂停时提供给下一位 agent 的最小续接指令（历史记录）

> 在 `C:/Users/Chase/Desktop/LensFlow` 接手 Identity Foundation & R3.1。先读本交接文档和用户完整附件。当前按用户要求暂停，先汇报待办与现场，不自动继续执行。用户恢复后，仅完成第 11 节 A 的本地证据/交付收尾；保留正式 R2 与 R3.1 候选，不做新 Dashboard，不重复重置，不迁移/发布云端，不输出 DPAPI 凭据。后端 362、前端 165 项最终回归已过，只有新修改/失败才扩大重跑。三账号仍为 controlled_fixture，绝不能写 PHONE_VERIFIED。管理员 UI 开启摄影能力已获用户批准并成功保存，bookable=false。

暂停时没有必须立即继续的业务提交、短信发送或数据库操作。

交接已分配给只读续接 agent `/root/handoff_receiver`。它核对了最终日志、暂停快照、截图索引时效及外部验证边界，未继续实施。该 agent 与当前主任务均等待用户恢复指令；它不是新建的用户侧独立聊天。若换全新 agent，可直接让其读取本文第 12 节。

## 13. 用户恢复后的本地收尾结果 · 2026-11-09

用户已明确要求“根据交接文档，完成上一个 agent 未完成的任务”。现完成第 11 节 A 的本地交付收尾；详见 [LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md](LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md)。第 11/12 节保留为暂停时历史，不再代表当前仍暂停或仍需重做同一套验收。

- 现场归属已重新确认：5173 PID17468 / 8002 PID29172 仍为原服务。系统端口查询没有输出的情况不等同于服务停止；直接 HTTP 与进程核查确认后沿用原实例，没有重启、清库或重复 launcher。
- 最新角色/API/C目录读回与暂停快照一致：#2 company_admin、摄影能力true、bookable=false；#3 photographer、能力和bookable均true；客户目录仅#3。平台订单对象仍403、摄影师成员列表仍403。
- 预约、订单、成品库、摄影师工作室状态及管理员成员入口均实际点击。预约详情返回保留status=pending，订单详情返回保留stage=active和q=2；摄影师资源返回候选的scrollY保持368。
- 补齐真正包含活动503错误提示的截图，故障flag在finally清理；重试恢复真实3条记录。活动当天详情、统计口径和ArrowLeft键盘提示已补验。
- 浅色光晕补齐真实指针在空白处定位点击的左上/中央/右下/离开序列及CSS坐标读回。修复touchmove/touchdown未取消已有鼠标光晕的局部问题；原光晕CSS与桌面效果未改。新增13项jsdom生命周期测试，**不等同于真实触屏验收**。
- 当前截图清单61项（40旧+21新），原32项hash不变。58项仅证明各自可见内容，1项派生总览、1项旧错误截图未入镜、1项新1280截图仅用于偏好弹窗，均在索引中明确。390补齐深浅首屏/资源/活动分屏；全页截图尝试失败，未冒称取得全页图。
- 本轮定向Vitest 6文件135项通过；先跑的30项是其子集。TypeScript/Vite通过、Oxlint通过且保留6项现有警告。前轮362后端/165前端日志已复核，没有重复整套后端回归或把重叠测试相加。
- 产品代码仅修改 `frontend/src/components/effects/useCardCursorGlow.ts`、新增同目录 `useCardCursorGlow.test.tsx`。本轮另新增收尾报告、截图及安全证据索引；不把整仓未提交成果记为本轮代码。
- `closeout-source-sha256.json` 提供81个相关当前文件的SHA，补充而不替代旧targeted comparison；不倒推历史测试哈希。`closeout-api-state.json` 与 `closeout-browser-checks.json` 记录实际读回结果。
- 浏览器恢复管理员候选页 `/dev/dashboard-r3`，临时viewport已reset，标签作为本地结果保留。没有保留明文凭据；正常登录/注销通过现有机制完成。

**当前边界：** `R3_1_VERIFIED` 仅限已列出的本地受控身份/API/桌面和响应式场景。真实触屏、SMS/SMTP送达、微信/HarmonyOS真机、在线PG和云端最终状态仍`NOT_VERIFIED`；三账号仍controlled_fixture，未达到`PHONE_VERIFIED`。`/dashboard` 仍R2，未自动切换、提交、推送或部署，保持`REMOTE_NOT_DEPLOYED`。后续应先由用户审查R3.1，再决定正式切换；第11节B/C需要各自外部条件与准确授权。
