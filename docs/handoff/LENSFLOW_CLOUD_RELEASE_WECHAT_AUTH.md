# LensFlow Cloud Release & WeChat Auth — 进行中证据

更新：2026-11-13（北京时间）。服务器API/Web切换及注册兼容补丁已完成；三个B端真实账号的基本公网密码登录及各自角色工作区已通过分层验收。今日#7摄影师本人密码登录、整页恢复、退出/重登及有限UI权限检查已完成；无授权订单的照片/修图/交付、跨公司完整隔离及本轮微信设备验收仍未完成。历史段落保留当时状态，以本节和最新执行回执为准。

## 当前结论

**新版LensFlow已实际发布至 https://lensflow.icu。** `forward-02/result.json`记录 `CLOUD_API_AND_WEB_DEPLOYED`：源库f3、真实User5管理员准备、新API镜像、正式Web、TLS及三条SPA路由/主JS与CSS逐字节SHA均通过。PG和proxy原容器保留，最终三容器均healthy、无OOM；原宿主服务/监听与资源准入通过。真实公网密码登录、三账号角色工作台和微信设备验收须另列，不用健康接口代替。

目前158平台管理员、134公司管理员、159摄影师均已完成各自真实公网密码登录及角色工作区基本验收。159还完成整页会话恢复、正常退出后受保护路由回登录、密码重登；订单列表实际为0，访问既有未分配订单显示无权限，成员管理和平台审核UI均返回工作台。此为具体场景的真实UI结果，不冒充未采集的HTTP403、全业务/跨公司验收或照片处理能力已验。

- 新API容器：`71d24a2bd1af68c96678ab931060419e85d1d23a9a93de5b311dae6835bc6757`。
- API镜像：`sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`；API source `0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93`。
- 最新Web source：`1324f7824fef1eb3b7f312fd6acd5c3c6e5f3985cdf450887d838edc51aa6617`；公网index SHA `2582d99701c662f607c7881973842efbe5a3c32014e832cf9ece4d0829b791ba`。`web-registration-01/result.json`已实际验证静态注册兼容补丁；此前forward-02的Web source `8288ec270bb802bcdfa61a484950bc8fcef2fa738c8b9686483fb88745b5ea2f`与旧index SHA保留为历史发布证据，不覆盖。
- 源库：`f2b4c6d8e090` → `f3c4a7b9d10e`，最终一致备份/独立实际恢复通过后才迁移。没有重复迁移或重复管理员授权。
- 原认证ID/额度保留；受限认证窗口已于 **2026-11-11 23:30:31北京时间** 过期。实际流程至少确认4条SMS（158准备1、134登录1及设密1、159注册流程至少1），未再次查询provider或服务端累计计数，不声明精确余额。原当前pilot上限5（另含此前准备1）、3号码白名单、WeChat身份请求20及手机号交换0均未自动续开或扩充。**短信/微信认证目前不能自动继续；既有可信手机号密码登录及公司业务并不受该pilot窗口限制，无需为已注册账号的密码/业务验收先修改远端配置。**

本轮没有重建旧S1三镜像、清理账号/卷、改动其他网站、CDN/DNS或宿主MySQL。

## 真实云端基线

单次新只读连接于 `2026-11-10T07:23:21Z` 完成，固定ED25519主机指纹通过，连接已关闭。

- ECS：8.138.5.87，原主机及Engine ID匹配。
- Project：`lensflow_s1_de6826c95049bd23`，API/PG/proxy共3容器，均healthy、OOM=false、RestartCount=0。
- PostgreSQL：16.15，revision `f2b4c6d8e090`。6用户、1公司、1成员、5预约、3订单、2照片、8条JWT撤销记录。所查五类关联孤儿数均为0，未验证约束数为0。
- LensFlow静态根：`/www/wwwroot/lensflow.icu`；只读取对应域名配置的路由投影和SHA，没有读取其他站点配置或跟随includes。
- 原6层Compose的路径/SHA已保存，未覆盖。
- 当时可用内存约12.8GiB、磁盘约42.3GiB；这是该次观测，后续写步骤仍重新检查。
- 回环health/ready200、匿名me401，公网HTTPS root/health200。另一本地公开TLS探测确认有效证书及身份API `private,no-store` 响应头；这只证明既有服务可用，不证明新版已部署。

证据：`cloud-release-evidence/preflight-01/result.json`、`cloud-release-evidence/public-baseline.json`。

## 三个真实账号：分层验收结果

| 目标 | 云端当前状态 | 本轮实际手机验证 | 本轮密码登录/角色验收 |
| --- | --- | --- | --- |
| 158****2836 | User5，已由既有CLI在源f3授予admin，保留微信绑定和客户业务数据，无公司成员身份 | 本轮1条真实Aliyun短信、本人OTP消费成功；不以f3回填替代真实验证 | VERIFIED：本人公网密码登录、实际平台公司列表、整页刷新会话恢复、退出后受保护路由回登录页、密码重新登录均通过 |
| 134****2836 | 公网成员页实际显示陈立智 #6、已激活公司创始人/管理员、时隙摄影工作室；2026-11-13本轮开始时兼任摄影师=true、允许预约=true，来源未核查，本轮原样保留 | VERIFIED：本人接收/消费独立登录SMS及首次设密SMS | VERIFIED：此前本人新密码登录及整页恢复；今日实际管理员会话可读取成员页。不得将本轮开始前的能力开关变化归因于本轮agent |
| 159****6554 | VERIFIED：真实注册及公司申请，实际UID#7；已激活摄影师为本轮开始前的既有状态、来源未知。本轮仅将允许预约true改为false，保存并刷新；本人公司状态页显示已激活摄影师 | VERIFIED：本人真实OTP注册并设置新密码，成功进入公司申请页 | VERIFIED：本人公网密码登录、摄影师Dashboard、成员状态、整页恢复、正常退出/密码重登；0授权订单、单个未分配订单拒绝及管理UI返回工作台均有实际证据，HTTP403/跨公司完整隔离/PhotoWorkbench未验 |

以上ID来自此次云端只读结果，不是本地fixture ID。既有平台管理员User4没有新版可信手机号密码登录候选。用户已明确拒绝保留旧邮箱管理员密码例外，要求真实管理员就绪后切换；未实现或启用该例外。用户另已同意本人通过一次性本机页面，为158现有账号使用最多1条真实短信首次设置密码。此准备不提权、不升级Schema、不切换API，保留微信客户身份。

## 本地代码增量

1. 导航Logo：公共、工作区、登录和效果预览导航统一使用用户原图，保留透明背景和完整比例。见 `LENSFLOW_NAV_LOGO_UPDATE.md` 与 `logo-nav-evidence/`。
2. 新增已认证首次密码设置：只允许NULL密码、可信同号PhoneIdentity、同一会话的专属OTP与HMAC操作证明；CAS更新、consume与审计同事务。已有密码绝不覆盖；不是忘记密码/重设功能。前端账户安全中独立展示，不把敏感值持久化。
3. 双身份：默认关闭的单User ID、精确Source SHA绑定。微信已有绑定的管理员可获得不可变customer投影和限定JWT；当前手机号/微信关系每次重查，精确路由与方法限制，不能进入B/平台/企业入驻/密码管理。旧非admin声明JWT不能因角色晋升继承平台权限。MediaGrant同样绑定客户作用域。
4. 新Cloud认证试点：独立ID、最多4小时、3个服务端手机号/B集合精确匹配、真实Aliyun allowlist相同；累计SMS最多6。原Pepper/同pilotID的预算跨会话、窗口和源码变更保留，不能通过重启退款。旧M2/Roadshow保护不放宽。
5. 受限管理员SMS引导：普通Staging管理员仍默认拒绝；只有新Cloud配置中显式指定的一个既有server User ID、可信同号、实际有效SMS challenge及当前受审窗口可签发正常管理员JWT。不会创建或提升角色，源代码不硬编码User5或实际手机号。

上述新配置随新版ECS API启用时已逐项校验来源和限制；现原窗口已过期。短信后续实际账号流程及计数边界以本节更新为准；尚无本轮微信手机号交换或身份交换调用。

## 本人真实短信与首次密码准备

`account-prep-01`于2026-11-10T13:52:02Z完成：供应商受理1次、初始化1次，`HOLDER_FIRST_PASSWORD_SAVED`，连接已关闭。真实OTP通过、密码写入与challenge消费及审计同事务完成。User5仍为client，不改微信绑定、业务数据、数据库结构或线上版本。本人已确认页面成功；浏览器复核成功提示，密码表单已清空隐藏。OTP与新密码不进入聊天/文件/操作回执。

其后建立了新的真实一致备份：155,678字节，SHA `f0105017254168edfd4bcd25c5f52cbe939b0b7cae60d323c5430755d811736f`，私有路径为`/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-ca3208cd/private-backup/pg-f45bb9fcc767295f/source.dump`。恢复副本`lf_cr_restore_f45bb9fcc767295f`已实际f2→f3、数据/约束检查通过，原API恢复且原服务基线通过；源库未迁移。

2026-11-11新增恢复副本管理员登录门禁。首个`admin-copy-01`在证据时间比较处停止，未授予副本管理员。单次`copy-time-diag-01`只读核查确认：ECS消费时间比Windows成功回执快0.265202秒；唯一challenge28.8518秒内消费、仍在有效期内、proof audit=0。仅给跨主机回执比较增加固定1秒容差，数据库内部期限/顺序/唯一性不放宽；超1秒拒绝测试通过。失败证据和原备份/副本保留。

新的`admin-copy-02`已在**恢复副本内**以真实SMS证据关联审计，并调用既有SHA校验的create_admin CLI准备该副本User5；不改变验证来源/verified_at/密码，不授予源库角色。真实f3迁移原本回填PhoneIdentity=trusted_migration、SmsChallenge=sms；这些字段本身不是本轮真实手机验证证据。当前本人密码验证页面已就绪（仅本机、无额外短信、3次手动尝试、截止2026-11-11 13:10:54北京时间），仍等待本人完成新image实际请求层login/me/权限/logout/同token401/relogin。此层不运行app lifespan、不等于公网ASGI启动或浏览器通过。

后续正式切换必须绑定此实际成功回执，并在旧API停止时重新作最终一致备份/恢复比较及源库f3迁移，再通过既有CLI授予源库User5管理员、启动已验证新API。禁止在旧API运行期间提前提权，也不启用User4邮箱管理员例外。

2026-11-11本人反馈未完成上轮页面并明确要求再开。`admin-copy-02`已关闭，authenticate=0。新的`admin-copy-03`计划SHA `16c051d1e596bf7d8992d34713f6c6640ef260b3a76228b856a660576bf82904`使用全新单次连接/nonce及60分钟绝对窗口；预留最后120秒清理。只读复用已准备的副本，重新核对原proof审计、实际消费challenge、首次密码审计和唯一授权审计，不再调用提权CLI，不发短信、不改密码。48项相关隔离回归及Ruff通过。

本人现已完成该页验证，并明确确认成功。`admin-copy-03/result.json` 于2026-11-11T08:31:03Z记录 `OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED`；`event-004.json`记录真实新镜像/PG副本密码登录200、me200、平台公司列表200、公司成员及普通订单详情403、订单列表200且为空、logout200、同枚旧Token401、重新登录200及再次退出200。status=3/authenticate=1，原服务校验通过、临时环境删除、连接关闭；源库未迁移/提权，服务未替换。`page-verified.png`为本人成功页实际浏览器截图。过期的一次性页面已关闭，不应继续使用；这仍是实际请求层副本验证，不冒充公网ASGI或公网浏览器登录验收。

## 正式切换执行记录（进行中）

- `cutover-01` 单次连接在 `WEB_INDEX_CHANGED` 处停止；只创建独立私有发布目录、上传/校验Web归档及私有stage，源库迁移/提权/API替换/Web发布均未执行。旧检查错误地把站点目录UID1002当作index文件UID；修正后仍要求旧964字节与固定SHA，index只接受已知UID0/1002并保留实际uid/gid/mode。原站点目录仍严格UID1002/mode0755，不改旧资产权限。
- `cutover-02` 在连接前发现root-owned favicon备份回执规则不一致，已保留冻结plan/grant并标记 `RETIRED_BEFORE_SSH`，连接未消耗。修复及相关回归50 passed/1 skipped（Windows符号链接权限不可用）、Ruff通过。
- `cutover-03` 实际核对index UID0/GID0/mode0644/964字节/旧SHA全部符合；随后在 `SWITCH_EXISTING_BOUNDARY_CHANGED` 停止，迁移/提权/替换/发布均false。原API仍运行；保留失败目录和证据。该粗粒度错误未返回具体差异，不能声称发现真实资源变动。
- 本地重现了历史runtime Ports省略未绑定5432项，而当前persistent projection包含5432=null的形态差异；仅将缺失与null视为无宿主绑定等价，所有非null绑定（包括异常空数组）继续严格比较，增加明确service/field错误码。相关71项通过、Ruff通过。新 `cutover-04` 使用独立nonce/目录/一次连接，不复用旧预算，正在执行；必须以其最终回执更新上线结论。

`cutover-04`最终实际结果（2026-11-11T11:33:38Z）：源库写入已停止，新的155678字节一致备份SHA `a3fc244f67819382c4ee3cd0a322ca28d8463e745e9c424ef545b9615e399c25`，路径 `/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-5d741b05/private-backup/pg-5d741b0580506080/source.dump`。新独立副本 `lf_cr_restore_5d741b0580506080`实际恢复、f3迁移、36原表数据/旧列、30外键、9项回滚约束检查通过，源库DDL权限预检通过。其后源库实际升至 `f3c4a7b9d10e`，数据对比通过，真实SMS证据与既有CLI同事务为User5授予admin。

随后API切换在 `SWITCH_PRESERVED_SERVICE_UNHEALTHY` 拒绝，尚未替换API，Web未发布。旧API保持停止，无旧Auth回滚。已核对proxy原健康检查依赖API `/health`，停上游会使其unhealthy；工具错误地要求此时proxy始终healthy。最小修复仅允许同ID、运行、无OOM/重启的proxy在计划停上游期间healthy/unhealthy，DB始终healthy，所有其他属性严格保留；API成功后proxy一次检查/reload、HTTP200并最多45秒等实际healthy，再做最终host guard。79项相关测试通过；新增前滚续接6项通过，Ruff通过。

`forward-01`计划SHA `3b6dfd6e38823c373d824d51100d2e7412b56b43dd11ce4e1417b8862d20b863`，新单次连接，无重连，不重复Alembic/管理员授权/短信或微信调用。实际再次核对旧API停止、PG healthy、同proxy运行但依赖上游而unhealthy、均无OOM/重启；备份/源f3/同号hash/唯一proof和grant/完整Compose/真实新镜像静态配置校验后，在Web路由文件SHA辅助函数处因str/Path接口不符停止。API替换未调用，Web未发布。失败证据保留；修复后新增Path接口测试，续接工具7项通过、Ruff通过。

**`forward-02`成功**（2026-11-11T11:44:44Z），计划SHA `27f78bea117bd4dd842334a02224d7bd0fe85ba086afb779acce1e468b7d0f73`。新单次连接，原认证截止/累计限额未变；源库迁移与管理员授权没有重复。API-only Compose启动新镜像，保留原PG/proxy，原proxy仅nginx-t和一次reload，API/代理均实际healthy。回环和公网health/ready200，匿名me与password状态401且private/no-store。新Web创建19个哈希资产，复用7个既有同SHA资产，旧资产未删；旧index私有备份后原子替换，原UID0/GID0/mode0644保留。公网 `/`、`/login`、`/register` 及主JS/两CSS实际字节和SHA匹配，TLS严格验证通过，原宿主服务/监听及资源保护通过，SSH已关闭。

最初公网登录页由浏览器打开，看到新导航Logo和真实短信/密码入口；截图 `cloud-release-evidence/forward-02/public-login-dark.png`只证明当时界面可见。其后的真实账号登录结果另见下节，不用该初始截图代替登录证据。

### 公网真实账号补验（2026-11-11，发布后）

158本人已确认进入平台审核。浏览器实际观察 `/platform/companies` 读取“时隙摄影工作室 #1 已审核/申请人#6”，整页刷新先显示“正在核验登录状态”再恢复受保护平台页；源码核对ProtectedRoute整页恢复必须GET `/auth/me`核验后才显示。账户安全实际显示“已设置登录密码”。随后正常退出，再访受保护平台页跳回登录；使用页面中本人已填写的现有密码提交，实际重新进入平台审核页，之后正常退出供下一账号验收。未读取密码、localStorage或JWT。**本轮没有直接重放公网同一枚旧Token，故公网same-token401仍NOT_VERIFIED；恢复副本此前真实401证据单独保留。** 当前管理员UID没有在界面直显，UID5归属来自另存的CLI/手机号核验，不把公司申请人#6当作管理员UID。

134由公开正式短信入口获准发送1条登录SMS，本人填码后实际进入 `/dashboard`，显示“时隙摄影工作室 · 公司管理员”与本公司订单#2/#3；成员页实际显示陈立智#6、已激活的公司创始人/管理员。兼任摄影师及允许预约均关闭，未操作。随后账户安全显示同号 `+86134****2836`，独立申请1条设密SMS，由本人填写新OTP及两次新密码并亲自提交。实际页面显示“登录密码已设置。可退出后使用同一手机号和新密码登录”，OTP/新密码输入框已清除。正常退出后，本人使用新密码登录成功，浏览器实际确认公司管理员Dashboard；整页刷新先核验公司权限，再恢复同公司管理员工作区。截图 `cloud-release-evidence/forward-02/company-public-password-dashboard.png`，其后正常退出供159注册验收。没有读取或记录新密码。

截图：`admin-public-platform.png`、`admin-public-security.png`、`admin-public-relogin.png`、`company-public-sms-dashboard.png`、`company-public-member-6.png`、`company-public-initial-password.png`，均位于 `cloud-release-evidence/forward-02/`。脱敏分层回执 `public-account-round-01.json`保留当时158/134阶段的结果与3条短信观察值，不覆盖为后续累计计数。

### 注册兼容补丁及159真实注册（2026-11-11）

第三号发送短信前发现真实前后端成功响应不一致：`POST /auth/business/register`合法创建`client`可信基础账户，旧RegisterPage仅接受`photographer`，会在账号已创建、OTP已消费后误报失败。已在发信前停止该流程，仅修正 `RegisterPage.tsx` 接受client/photographer且要求正安全整数UID，admin/未知角色/非法UID仍拒绝；未改变后端注册身份、公司审批权限或设计系统。相关DOM测试13项通过，TypeScript、定向Lint与正式Vite Build通过；最初错误测试配置的“No test files”未计通过。

`web-registration-01/result.json`于2026-11-11T13:40:14Z记录 `WEB_REGISTRATION_PATCH_DEPLOYED`。新静态包source `1324f7824fef1eb3b7f312fd6acd5c3c6e5f3985cdf450887d838edc51aa6617`、归档SHA `cee673c8644f89a4044f0e7375eb447cbb29af28476e7d4ae9697b6d8436cfee`、7,966,720字节，index SHA `2582d99701c662f607c7881973842efbe5a3c32014e832cf9ece4d0829b791ba`。只创建8个新哈希资产并复用19个同SHA资产，原index私有备份后原子替换；原API、数据库、认证配置均未变，无provider调用。公网三SPA路由、主JS/两CSS与TLS校验通过，原服务基线通过，连接已关闭；原归档、执行回执及失败证据保留。

159持有人随后按一次正式注册流程获取短信，亲自填写姓名、真实OTP及新密码并提交，确认注册成功。浏览器实际显示 `/company/status`、当前账户姓名、尚未关联企业及加入/创建公司选项，截图 `cloud-release-evidence/web-registration-01/photographer-public-registered.png`。该截图证明真实基础账户已注册，不证明成员审批或摄影师激活。

主agent选择实际返回的时隙摄影工作室并只点击一次“提交公司申请”；当时页面进入公司权限核验，随后的只读读取因自动审批检查额度耗尽未能执行。该错误不是业务失败，也不是判定操作不安全，未重发短信或重复提交申请。

### 2026-11-12只读续核与待办边界

2026-11-12 11:26（北京时间），主agent通过新的公网页面只读确认159为“加入企业申请待审核／时隙摄影工作室／成员等待审核”，截图 `cloud-release-evidence/web-registration-01/photographer-public-pending-20261112.png`。原申请不重复提交。当时159的UID尚未在界面核对，成员审批、摄影师激活及该号独立密码登录/摄影师工作区均未验证；该历史快照不代表11月13日续核后的状态。

截至2026-11-12，该阶段等待134本人以现有密码登录成员页，核对新待审成员身份后再按明确授权审批。源码只读核查确认：普通 `/auth/login` 密码分支经 `email_identity.password_user()` 验证可信手机号和密码，不调用pilot窗口；`get_current_user()`、`/business/session`、加入及成员审批同样不检查pilot时间，但JWT有效期、撤销、当前账号及公司成员权限仍必须通过。JWT源码默认1440分钟不是远端配置实测，也不保证浏览器旧Token仍有效。短信及微信 `admit()` 会调用 `auth_pilot.require_window()`；原窗口已过期，不得自动续窗、发信、调用微信或扩大预算。该日续核没有SSH、新发信或服务器配置变更。

现有凭据、OTP、一次性code、JWT均不进入交接文本。短信至少4条为流程观察下界，不是再次读取provider计数；未查询实际累计账目或精确余额。

### 2026-11-13成员状态续核与预约资格关闭

用户已明确确认将时隙摄影工作室#7作为摄影师、客户预约资格保持关闭，不修改#6、不分配或新建订单。今日浏览器先读取实际状态，发现陈立智#7已经是已激活摄影师，但“允许客户预约”为true；#6仍是已激活公司管理员，且兼任摄影师及允许预约均为true。这些都在本轮操作开始前已存在，与旧快照不同；没有核查此前变更来源，不能将其归因于本轮agent或用户，也没有重复激活成员。

主agent按已确认范围仅取消#7“允许客户预约”，点击一次“保存成员设置”，实际出现“成员设置已保存”提示。随后整页刷新并重新读取，#7仍为已激活摄影师、允许预约=false；#6原有company_admin身份及两个true开关保持不变。证据为 `cloud-release-evidence/web-registration-01/member-7-preexisting-state-20261113.png`、`member-7-saved-20261113.png`、`member-7-persisted-20261113.png`；脱敏不可覆盖回执 `member-7-confirmed-20261113.json`分别记录前置观察、实际一次保存与刷新读回。

该阶段结果先证明管理员侧成员#7的当前身份及预约关闭已保存，不能单独证明159本人登录和影像业务。其后完成的本人密码及有限权限UI验收见下一节；PhotoWorkbench仍未验收。今日没有SSH、新SMS、微信调用或服务器配置变更；11月11日原认证窗口依旧过期，未续开或修改计费额度。

### 2026-11-13摄影师本人公网密码与有限权限验收

159本人使用既有密码登录后，浏览器实际显示 `/dashboard` 的“时隙摄影工作室 · 摄影师”；`/company/status` 显示“企业访问已开通”、成员已激活及摄影师身份。整页刷新后身份保持。`/orders` 实际显示“已读取0个授权订单”，没有用合成订单或额外分配订单填充画面。

只读访问既有未分配 `/orders/2`，最终页面显示“没有权限访问此订单”。没有单独采集该请求的HTTP状态，**只能记录真实页面拒绝，不能写成实测403**；另存的loading截图只是过程证据，不计为拒绝结果。直接访问 `/company/members` 和 `/platform/companies` 均返回摄影师 `/dashboard`，证明这两个实际UI路由保护场景，不等于后端对应接口状态码已经独立验证，也不代表跨公司完整隔离已通过。

随后正常退出，再访问 `/dashboard` 返回登录页；通过同一159账号页面已填写的既有密码提交，实际重新进入摄影师Dashboard。未读取或记录密码、OTP或Token，没有注入JWT。正常退出及页面保护与“同一枚公网旧Token重放401”仍分开记录，后者没有直接执行。

预约目录另有实际无认证HTTPS读取：`GET https://lensflow.icu/api/v1/companies/1/photographers`，TLS校验通过、HTTP200、返回摄影师ID仅 `[6]`，#7未在可预约目录，符合预约资格关闭。已有回执 `cloud-release-evidence/web-registration-01/member-7-public-directory-20261113T030601Z.json`保持原样。

真实截图为 `photographer-password-dashboard-20261113.png`、`photographer-membership-20261113.png`、`photographer-empty-orders-20261113.png`、`photographer-unassigned-order-denied-20261113.png`、`photographer-members-guard-20261113.png`、`photographer-platform-guard-20261113.png`、`photographer-logout-guard-20261113.png`、`photographer-password-relogin-20261113.png`，均位于 `cloud-release-evidence/web-registration-01/`。新建不可覆盖的脱敏汇总回执 `photographer-public-acceptance-20261113.json`绑定截图与独立公共目录回执的SHA。

至此三个B端真实账号各自的基本密码登录和角色工作区均通过；这不等于全业务/跨公司权限、真实照片像素处理或交付、微信真机已通过。#7当前无授权订单，PhotoWorkbench、真实照片修图和正式交付继续为NOT_VERIFIED。今日未进行SSH、短信发送、微信调用或服务器配置改动，原认证窗口保持过期且未续开。

## 构建产物

最新Web：`artifacts/cloud-release/web/20261111T133748933367Z-1324f7824fef/`

- Source SHA：`1324f7824fef1eb3b7f312fd6acd5c3c6e5f3985cdf450887d838edc51aa6617`。
- Archive SHA：`cee673c8644f89a4044f0e7375eb447cbb29af28476e7d4ae9697b6d8436cfee`，7,966,720字节；真实发布回执 `cloud-release-evidence/web-registration-01/result.json`。
- 实际仅更新前端注册成功响应兼容；API镜像、数据库、认证窗口、额度和所有原始执行回执保留。

历史首版Web：`artifacts/cloud-release/web/20261110T122218154338Z-8288ec270bb8/`

- Source SHA：`8288ec270bb802bcdfa61a484950bc8fcef2fa738c8b9686483fb88745b5ea2f`
- Archive SHA：`7c74f18f7f1a91b0fa439b54f87bde104c0057e8e7c08c33d50ced514f39d3c1`
- Archive：7,966,720字节，实际应用静态依赖逐成员校验。排除phase6/7调试入口和未引用的public粒子副本，源文件保留。
- 归档原始元数据为 `WEB_PACKAGE_VERIFIED_NOT_PUBLISHED`；现已由上述forward-02实际发布，原归档/元数据保留不覆盖。

API：`artifacts/cloud-release/api/20261110T122542537984Z-664da74c643c/`

- Source SHA：`0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93`
- Release SHA：`664da74c643cc1f5ebeecd2134ceedd7de881bd8712a3548316832d95b742e6c`
- Context SHA：`9def00bc0c5c2c2efc19383f2df56e166844e1ca802c7f9e46eb22122912a469`，1,013,760字节，189个成员。
- Operator SHA：`9b78ae1b55b3ffa3ccd1fbed452b18bdb4efccdebbc96e669049172859bd2551`；旧source manifest外的create_admin脚本另以此SHA和image label绑定。
- 已实际构建的镜像：`sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`。
- 仅复用原API依赖层，network=none，无拉取、安装依赖或PG/proxy重建。新镜像user10001，原source runtime verifier通过。
- 远端目录：`/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-ca3208cd`，0700。
- 构建原始回执为 `REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED`；现已由上述forward-02实际替换原 `sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583`。原镜像/归档/失败记录保留。

首个构建尝试在Docker build前被 `.env.example` 模板检查拦下；原失败目录和证据保留。只放行旧source manifest要求的固定公开模板路径后，用实际归档189个成员离线复核，再执行新的独立计划。第二次单次SSH5.953秒完成，原服务/监听基线通过，未替换服务或触及数据库。见 `cloud-release-evidence/build-01/`、`build-02/`。

## 已执行的测试

- 前端最终相关合并回归：7文件53项通过；TypeScript/Vite Build通过；Oxlint退出0，6条既有警告。
- 导航真实浏览器：1440/390px，公共/登录/注册/工作区，深浅主题，正常隔离账号登录及Logo键盘返回。Console error列表为空。不是云端、SMS或真机证明。
- 密码首次设置：44项首轮通过，随后新增8项通过（44 deselected），当前52个不同用例均已执行。SQLite/非发信mock；实际PG并发和用户输入仍未验证。
- 双身份与公司租户最终相关完整回归：88 passed，1条既有Starlette/httpx警告。此前122项旧Wechat/M2/customer回归为更早代码状态的证据，不能当最终完整后端回归。
- Cloud/旧pilot/Staging回归：91 passed、1 setup error（SQLite不满足Staging PG启动条件）；错误测试改为明确的请求层测试后，14项目标用例通过（44 deselected）。没有把原失败计为通过，也没有关闭生产启动保护。
- 发布工具合并本地109项通过；修正模板规则后构建专属18项及实际189成员复验通过。均为本地替身，真实镜像成功另以上述远端证据为准。
- 新增Python模块相关Ruff通过。没有执行无关完整S1部署测试或声称完整后端回归已通过。
- 注册兼容补丁：`RegisterPage.test.tsx`默认Vite配置13项通过；`tsc -b --noEmit`、定向Oxlint和`npm run build`通过。静态补丁工具3项隔离契约测试与Ruff通过；这些测试不代替其后的159真实注册及公网发布证据。

## 接下来与边界

以下保留2026-11-10首次副本演练的历史结果，不表示当前源库仍为f2；当前源库f3和后续最终备份/迁移以cutover-04、forward-02回执为准。真实PG16恢复演练已执行。2026-11-10T13:26:52Z，独立副本`lf_cr_restore_e2f06bc5c930a77e`由f2升级至f3，36个原表的数据/旧列对比及30个外键检查通过；9项约束探针均产生预期23514/23505并回滚，schema_ready=true。当时源业务库仍为f2，原API已恢复，health/ready200、匿名me401、原服务/监听保护检查通过。

私有一致备份155,083字节，SHA `da4ba0256a492b8f5b0368744ea3bb79825263372a5642acf6a4fc26825794b2`，位于本轮独立发布目录的`private-backup/pg-e2f06bc5c930a77e/source.dump`，0600。首次恢复比较发现一个partial index的varchar[]→text[]等价反解析差异，先停止并恢复原API，再单次只读核查确认105个索引中仅此一项差异；仅复用原有限字面量cast规范化后，在新连接中复用原恢复库完成迁移。失败和诊断证据均保留，没有删除或覆盖恢复库/备份。

证据：`cloud-release-evidence/pg-rehearsal-01/`、`index-diag-01/`、`pg-resume-01/result.json`。结论为`SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED`，release_ready=false，不能当作源库迁移、管理员登录或版本上线。账号首次密码准备完成后，旧备份将不再包含最新密码/OTP审计；实际升级前仍需新的一致备份和恢复比较。

真实SMS/三个号码的新密码输入由持有人在正式页面完成；微信原生授权由本人手机完成。无需、也不应在聊天中提供验证码、新密码、一次性code或Token。HarmonyOS不在本轮扩展范围。

| 状态 | 本轮结果 |
| --- | --- |
| PUBLIC_HTTPS_VERIFIED | 最新注册补丁TLS、SPA三路由index、主JS/两CSS字节SHA及API private/no-store已实际验证 |
| CLOUD_DEPLOYED | VERIFIED：auth-continuous-02已实际上线持续认证API；Web仍为web-registration-01静态版本。PG/proxy保留，发布时原服务基线通过 |
| POSTGRES_MIGRATION_VERIFIED | VERIFIED：cutover-04最终一致备份/独立PG16恢复、数据约束验证后源库实际f2→f3 |
| REAL_SMS_SENT / PHONE_VERIFIED | VERIFIED：158真实SMS/OTP准备、134登录/设密SMS及本人消费、159真实OTP注册；至少4条流程观察值，未查询provider累计计数 |
| PASSWORD_LOGIN_VERIFIED | VERIFIED：158公网密码登录/退出/重登，134本人新密码登录及整页恢复，159本人密码登录/整页恢复/正常退出后密码重登 |
| PLATFORM_ADMIN_VERIFIED | VERIFIED：真实158公网平台公司审核、整页会话恢复与密码重登；UID5关联另由CLI证据确认 |
| COMPANY_ADMIN_VERIFIED | VERIFIED：134真实短信与新密码登录、整页恢复、公司Dashboard/成员#6；11月13日本轮开始时摄影/预约开关已true，本轮保留、不归因此前变更 |
| PHOTOGRAPHER_VERIFIED | VERIFIED_BASIC_PUBLIC_UI：159本人密码、激活成员/摄影师身份、工作台、整页恢复、退出重登及有限UI权限场景；无授权订单的PhotoWorkbench/修图/交付和跨公司完整隔离仍NOT_VERIFIED |
| WECHAT_LOGIN_VERIFIED | USER_CONFIRMED_REAL_DEVICE_CUSTOMER_ACCESS：11月13日本轮手机客户页看到自己的业务；未采集原始HTTP或Token |
| WECHAT_PHONE_VERIFIED | VERIFIED_USER_CONFIRMED_NATIVE_PHONE_AUTH：本轮原生拒绝提示正常，确认授权后恢复原客户及原有业务 |
| WECHAT_DEVICE_VERIFIED | VERIFIED_USER_CONFIRMED：手机客户业务、原生手机号授权、关闭重开、退出保护及微信身份重新登录；未独立采集原始HTTP |
| MINI_PROGRAM_RELEASE_READY / MINI_PROGRAM_PUBLISHED | NOT_VERIFIED |

回退原则：保留旧Compose/卷/媒体/JWT/Pepper和发布目录，任何失败先停本轮有归属操作、保留证据；不自动降级f3、不覆盖活库或删除未知资源。精确执行记录优先于此进行中摘要。

## 2026-11-13 微信真机续窗 01（当前状态）

用户确认可用原绑定微信扫码且至少剩余 1 次免费手机号额度，并明确批准 plan SHA256 `f136eb8787d48754df70c3b9a53ba45d4f112cba7bac10c8a90571b28145a5e6`。新的单次 SSH 已执行并关闭，不能重用。窗口为 `2026-11-13T03:29:39Z` 至 `07:29:39Z`，北京时间今天 11:29:39～15:29:39；不会自动延期。

真实远端回执 `cloud-release-evidence/wechat-window-01/result.json` 为 `WECHAT_ONLY_WINDOW_VERIFIED`。仅新增 `/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json` 第八层，并以同一镜像重建 API；当前 API 容器更新为 `df95db1bf6d6bd4b105d1ebca47c5ace4229d058b79f8e7add26fead862d0ba3`。API 镜像与 source 不变，PG revision 仍为 f3；PG/proxy 容器、原七层配置、JWT/Pepper、白名单、卷和媒体保留。三个容器实际 running/healthy、OOM=false、RestartCount=0，原服务及监听检查通过。无镜像构建/导入、迁移、建号、Web 发布或业务写入。

执行前后累计用量一致：短信 3、微信身份请求 0、微信手机号交换 0。保留同一 pilotID，将短信累计上限从 5 收紧为 3，故新短信预算为 0；微信身份累计上限保持 20，手机号累计上限 0→1。操作程序本身供应商调用数为 0。此计数仅代表续窗完成时刻，不把之后客户端自动身份恢复假定为零调用。

本地针对性验证实际执行：两份新工具测试合计 **81 passed in 0.25s**；四个新 Python 文件的 Ruff **All checks passed!**。这证明本地工具边界，不替代真机验收。

官方 CLI 两次生成小程序预览均失败，明确返回微信 **code 10：需要重新登录**，即使命令退出码为 0 也没有标为预览成功。两次尝试之间，用户扫描官方 `cli.bat login --qr-format image` 的开发者工具登录码并确认，CLI 返回 `√ login`；后续 `islogin` 也明确返回 true，但预览仍被微信拒绝。开发者工具登录码不是 LensFlow 小程序预览码。CLI 打开 LensFlow 项目后，Windows UI 捕获未正确显示该工具内容，未据此点击或更改设置。

随后用户在官方工具内手动生成小程序预览码，并提供真实截图（图上失效时间为11月13日12:06）；11:41核对时仍有效。本人扫码后确认“已进入客户订单页，看到自己的业务”。已将原图按原字节保存在 `wechat-window-01/user-manual-preview-20261113.png`，并新增 `real-device-identity-01.json`，标记为用户确认的真实手机客户业务访问；未解码二维码、提取Token或采集原始HTTP，不把手动报告冒充独立抓包证据。

随后本人按“我的→退出本次会话→登录客户账户→原生手机号先拒绝一次、再确认一次”操作，明确确认“拒绝提示正常，授权后恢复原客户并看到原业务”。对应 `real-device-phone-01.json`。本轮获准的一次手机号授权已完成，不再请求手机号，不新增账号、不提交额外身份关联或新预约。

最后本人确认“重开正常，退出后需登录，微信恢复后原业务正常”，完成关闭重开、正常退出后的个人业务保护，以及仅使用已有微信身份恢复的真机步骤。对应 `real-device-session-01.json`。`auth.ts` 的 `verifyCandidate` 实现会分别检查登录响应与同枚会话请求 `/auth/me`，两者均须为client且ID相同后才接受；这是已读代码所要求的校验，并非本轮采集了响应报文或确证了数值UID。

本轮真机验收来源为用户本人逐步操作并反馈，区别于操作程序的服务器回执。未采集一次性code、Token或原始HTTP；未独立读取本轮真机最终UID，未用同枚客户Token对平台/企业管理接口做负向HTTP测试，也未验证另一真实客户的隔离、注销后旧Token重放401、照片选片或正式交付。以上继续 `NOT_VERIFIED`。微信身份/手机号累计计数在 CLI/手机使用后没有再次远端查询，不能把续窗完成时的0当作此刻实测值；单次SSH已耗尽，不自动再连或重置额度。

当前成果为最长至今天15:29:39的受限真机联调，正式小程序仍未上传审核或发布；现有隐私/帮助文案尚有受控试点或旧Mock说明，需在单独正式发布范围内清理和核验。到期会关闭新的微信认证准入，不影响本轮已上线的普通密码登录逻辑；不会自动恢复短信额度或延长窗口。

## 2026-11-13 18:11:59 持续认证实际发布（当前生效状态）

本节替代上一节关于“当前仅受15:29:39限时试点”的描述，前文保留为历史步骤证据。用户明确要求全部有效+86用户开放短信注册/登录及微信授权，并明确不设置费用型每日全站上限。

**auth-continuous-02已实际部署**：新source `5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673`，新ImageID `sha256:bec45d3a4bdfa770cc55be324b41d8e87d27143d894f318d178731a39c60e4c8`，新API容器 `ee60d9bbe999b2df59b14716b0880656497c805bfc80d59174bd3a0f62bfb530`。回执 [auth-continuous-02/result.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/result.json) 状态为 `CONTINUOUS_AUTH_API_DEPLOYED`。

实际运行验证为 `audience=public-cn`、`dailyBudget=unlimited`、`continuousRuntimeExpiresAt=null`。继续使用自有staging/auth-m2-r1资源保护，没有通过改APP_ENV绕过限制。持续模式不依赖旧窗口/允许名单/试点累计额度；保留短时及每主体反滥用、可信手机号、注册普通角色、企业审批、JWT撤销和UID5微信客户投影。原试点数据和允许名单未删除或重置。

API/PG/proxy均真实healthy、OOM=false、RestartCount=0；源码/runtime和依赖集合验证通过。PG revision仍f3，原8层/密钥/站点/卷/媒体和原服务边界保留。无迁移、账号写入、供应商调用或Web/客户端发布。02执行连接已关闭、预算已消耗；22:10:05只是本轮操作授权截止，不是认证运行到期时间。

01曾因Windows本地生成两条反斜杠Linux路径，在远端纯校验0.0秒停止，未查询/写入或上传/构建/停API；已保留原工具和全部失败证据。02独立修正并在prepare/load执行接收端同一纯路径/计划校验，最终148项本地发布工具测试通过；应用源码和445项隔离业务测试所对应的发布包未变化。

发布后本人仅执行已有微信身份恢复，明确确认“微信恢复正常，原客户业务可见”。该操作在旧试点15:29:39截止后、持续模式新source部署完成后进行，证据为 [post-deployment-wechat.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/post-deployment-wechat.json)，记录为 `USER_CONFIRMED_REAL_DEVICE`，不冒充独立抓包或确证数值UID。持续认证配置已上线并完成此实际微信恢复验收，不再需要试点续窗。

不会把此前旧source真机手机号成功冒充新版本重测。新版本真实SMS/手机号收费动作本轮未重复执行；小程序正式发布、隐私文案及完整跨账号/管理HTTP负向矩阵仍分别记录。部署程序0供应商调用与用户真实微信身份恢复是不同阶段，不能把前者解释为后者没有调用官方微信。

实现、配置和状态见 [AUTH_CONTINUOUS_RELEASE.md](C:/Users/Chase/Desktop/LensFlow/docs/handoff/AUTH_CONTINUOUS_RELEASE.md) 与 [CONFIGURATION.md](C:/Users/Chase/Desktop/LensFlow/deploy/auth-continuous/CONFIGURATION.md)。
