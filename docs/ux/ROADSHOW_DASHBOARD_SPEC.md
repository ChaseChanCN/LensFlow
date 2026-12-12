# Roadshow Dashboard：角色首页与下一步任务规范

日期：2026-11-03。状态：**UX ARCHITECTURE FREEZE / 方案待实施**。本文件属于诊断与设计决策，不代表产品已修改、浏览器验收通过或已发布。

## 1. 目的、依据与边界

首页只回答：**“我现在需要处理什么，点击后到哪里继续？”** 公司经营报表、客户功能、全量资源目录不进入首页。公司管理员与摄影师可以是同一个人；`company_admin` 管理身份和 `is_bookable` 接拍资格必须分别表达。

本轮读取当前工作树中的 `ROADSHOW_B2B2C_HANDOFF.md`、`docs/handoff/ROADSHOW_WEB_HANDOFF.md`、`ROADSHOW_BOOKABILITY_FIX.md`、`ROADSHOW_API_CONTRACT.md` 及下列实际源码。已检查仓库树和上级目录，未发现本仓库适用的 `AGENTS.md`。现有大量未提交文件是审计基线，不能据此重置或覆盖。

本文仅新增文档：没有修改产品代码、服务器或数据库，没有创建预约、成员或订单，没有执行业务写入、构建、回归、发布或 commit。浏览器检查由主任务单独记录；本文的“当前问题”基于源码，**不声称当前页面截图已经确认**。旧 handoff 中的构建、DOM、Edge、用户手机确认均保留各自原有证据范围，不能当作此次 UX 方案的验证。

本轮浏览器证据索引由主任务写入 `docs/ux/evidence/browser-manifest.json`。如其中使用全 API 拦截与私有合成回放来截图当前组件，其结论仅为 **`RENDER_VERIFIED_SYNTHETIC_READ_ONLY`**：证明当前组件在给定数据下的呈现，不证明线上真实数据、实际角色权限或真实业务操作通过。公开实时页面与匿名跳转另按 manifest 中各自的证据类别解释；本文不将其提升为受保护首页的实证。

文内源路径均相对 `C:\Users\Chase\Desktop\LensFlow`；行号对应本轮读取的工作树。用户角色依据当前服务器 `/auth/me` 和 `/business/session`，不根据页面标题、JWT 本地解码或 `User.role=photographer` 推断公司管理员权限。

## 2. 当前首页实际包含什么

| 当前模块 / 符号 | 真实来源、裁剪和点击 | 权限与重复问题 | 冻结决策 |
|---|---|---|---|
| 公司名标题、说明、管理预约入口 | `DashboardPage.tsx:40` 的 `WorkspaceHeader`；公司名取 session；入口 `/bookings` | company_admin、photographer、staff 使用相同“继续摄影工作”语气；顶部主导航也有预约入口 | 保留紧凑公司/身份上下文；首页中的预约入口只附着在预约任务区，不再作为并列大入口 |
| 待确认预约 | `DashboardPage.tsx:22-24,29-38,41,50`，`GET /bookings` 后筛 `pending`；初始 3 项，点“更多”仅本地加 3；条目 `/bookings/:id`，内嵌 `BookingConfirmation` | 数据是当前授权集合；staff 看得到预约但没有确认控件。与 `/bookings` 的条目及确认功能重合，合理保留摘要，但目前首页没有“去预约列表”的尾部范围说明 | 保留为任务摘要；首页和预约列表只显示状态并进入详情，分配/确认唯一位置为预约详情；staff 改为只读“待确认预约动态” |
| 首次使用空态 | `DashboardPage.tsx:28,42`；只有订单与预约均成功、订单为零且 pending 为零时触发 | “客户通过客户端预约”适用于有效公司，不能替代待审/停用/暂停说明；即使有已确认/已取消预约、尚无订单，也会被当作首次使用 | 用角色与状态对应的空态替代统一“从一次拍摄开始”；已收到非 pending 预约时说“暂无需处理的预约/订单”，不声称从未使用 |
| 继续工作 | `DashboardPage.tsx:25-27,43-48`；`GET /orders`，按 `updated_at || created_at` 降序；非终态均 active，显示 4 项；“其余” `/orders?stage=active` | “最近更新”不等于最紧急；等待客户/分析中与可主动推进的工作混排；当前使用图片工作卡，每个可见卡另读 catalog/封面。staff 卡的 CTA 仍由纯状态 `workflowFor` 生成，可指向上传/分析/修图写路由，之后才被门禁挡住 | 保留订单任务，改为状态驱动的紧凑行；分“需推进”与“等待/观察”，每单出现一次；staff 一律进订单只读详情 |
| 最近成品 | `DashboardPage.tsx:51` → `RecentRenditionSummary.tsx:8-18`；`GET /renditions?state=ready&limit=50` 的第一项；点击 `/orders/:id/delivery-library?state=ready` | 只按全局 `user.role===photographer` 启用，不能区分 staff；全局列表使用只读 scope，staff 可能加载到元数据，但目标页有 write 门禁。第一项是最大 rendition ID，非最新更新时间；“ready”不表示已正式交付；与交付库入口重复 | 从首页移出，交付库保留。首页由 `WAITING_DELIVERY` 订单进入 `/orders/:id/delivery`，不把保存版本作为正式交付完成 |
| 最近结束的订单 | `DashboardPage.tsx:27,52-55`，同一订单集合终态前 3；`/orders/:id` | 与 `/orders?stage=finished` 重复，稀释“现在处理什么”；排序是订单更新时间，不是结束事件时间 | 不作为首页独立模块；订单列表保留已结束筛选。需要查询历史时用主导航订单入口 |
| 未接入：首页 todos、成员待审、预约资格阻碍 | 首页未导入对应 API；后端存在 `/todos`、`/company/members`、摄影师目录；公司详情在 session | 管理员看不到待加入成员或“无人可分配”的原因；不能把已有 todo 表直接当公司统一任务中心 | 加入有真实数据的管理员提醒；P0 不接 todos 主队列，原因见第 7 节 |

表中简写的前端文件分别位于 `frontend/src/pages/photographer/DashboardPage.tsx`、`frontend/src/components/workspace/RecentRenditionSummary.tsx`、`frontend/src/utils/orderWorkflow.ts`。订单工作卡实现在 `frontend/src/components/workspace/OrderWorkItem.tsx:13-41`，它是订单列表的合法工作流入口，不要求为缩小首页而删除整个订单工作流。

## 3. 角色与落地首页

| 当前有效身份 | 首页 / 首要任务 | 可见工作范围 | 首屏不得出现 |
|---|---|---|---|
| 已审核公司 + active company_admin | `/dashboard`；先解决无法分配的预约资格阻碍，再处理待确认预约、待加入成员及需推进订单。管理员自己接拍时，自己的订单用“我负责”标识，与公司管理身份并存 | 本公司全部预约/订单，加显式本人 NULL-company 历史记录；公司级数据与历史记录标明范围，不能把两者相加叫“本公司总数” | 平台入驻审批、客户预约/选片/确认成品按钮、伪经营 KPI |
| 已审核公司 + active photographer | `/dashboard`；处理本人可接受的 pending 预约、本人需推进的订单；等待客户/分析中的订单降为观察信息 | 本公司本人已分配订单；本公司本人预约及未指定摄影师的 pending 预约；本人 NULL-company 历史记录 | 分配其他摄影师、成员审核、公司审批、可编辑的本人预约资格开关 |
| 已审核公司 + active staff | `/dashboard`；查看本公司工作进度与预约动态，明确“只读员工”；主操作是打开订单/预约详情了解状态 | 本公司只读业务及显式本人 NULL-company 历史记录；历史例外逐单判断 | 上传、分析复核、修图、导出、交付库、确认分配按钮；不得用一个注定被拦截的写页按钮代替只读入口 |
| 平台管理员，global `admin` | **`/platform/companies` 就是首页**；默认待审核列表，处理真实公司入驻申请；暂停/恢复为筛选后的次级管理 | `/platform/companies` 的授权公司申请元数据；不由平台身份继承摄影师私有像素能力 | 企业“经营空白页”、摄影师工作台、公司内部成员管理、虚构全平台订单或收入统计 |
| 待审 / rejected / disabled 成员，pending / rejected / suspended 公司，无公司 | **`/company/status` 就是当前可工作的首页**；说明公司状态、成员状态、审核原因和下一步；适用时重新申请/刷新或查看本人历史订单 | session 中的本人申请状态；历史例外独立核验 | 空白经营看板、以 0 代替不可读的租户数据、在审核前暴露企业业务列表 |
| C 端 `client` | 企业 Web 拦截页，提示在微信 / HarmonyOS 操作；既有返回企业登录能力 | 不挂载企业首页查询 | Web 客户首页、代客户提交选片、客户确认修图/收片 |

当前重定向已基本存在：`frontend/src/components/business/BusinessRoute.tsx:22-32`；登录成功位置 `frontend/src/pages/auth/LoginPage.tsx:41`；首页路径挂载 `frontend/src/App.tsx:41-59`。本方案保留这些路由，不增加统一的空白 `/home`。历史写权限例外必须核验该订单确为 `company_id=null && photographer_id=currentUser.id`，不能把 `legacy_access_available=true` 作为租户或任意对象的写权限。**当前前端存在条件缺口：没有有效公司访问且 legacy 标志为 true 时，`hasBusinessWriteAccess(session)` 会直接返回 true**（`frontend/src/api/business.ts:49-53`），因而 `BusinessRoute.tsx:19` 的 `needsLegacyCheck` 不会启动；不能声称所有 legacy 写路由已经经过前端逐对象核验。有效 staff 的正常分支可能进入 `BusinessRoute.tsx:20-21,30-32` 的逐单检查，但这不覆盖上述分支。真实逐对象授权仍由后端 `backend/app/services/tenancy.py:57-82` 的 `authorize_business` 和 `backend/app/services/photo_access.py:12-29` 的 `require_order_access/require_photo_access` 等执行。P0 要修正前端能力展示与 legacy 检查条件，按真实对象决定是否呈现写入口；**不放宽或替代后端授权**。

## 4. 首页的内容层级

首屏从上到下为：紧凑身份/公司状态行 → 确有阻碍的管理员提醒 → 待确认预约 → 需推进的订单。没有预约待办时，需推进订单自然上移。成员待审提醒采用同一区域中的一行事务提醒，不与预约、订单做等面积卡片。

等待客户、分析中、未来拍摄安排等放在较低的“等待与安排”列表；staff 的主要区域改为“公司工作动态”，无需硬造个人待办。移动端保持相同语义顺序，列表按行展开，操作文字不被图片或身份标签挤出。页面不新增巨型 Banner、欢迎口号、收益数字、重复入口矩阵或全量缩略图墙；既有全局设计系统和业务页面继续使用。

下面的 D0–D5 是**模块定义，不是六张等大的卡片**。D0 是上下文行；D1 是条件事务提醒；D2、D3 是主列表；D4 是低优先级观察列表；D5 是非有效公司用户的替代首页。平台首页独立定义为 D6。每个保留模块的七项内容是实施与验收约束。

### D0：公司、角色与数据范围上下文

| 必需项 | 规范 |
|---|---|
| 目标用户 | 有效 company_admin / photographer / staff；有历史例外时附加历史范围标签 |
| 用途 | 让用户知道当前为哪家公司、以什么身份查看；staff 明示只读。company_admin 的 `is_bookable=false` 仅说明“本人未开放客户预约”，不说管理员身份异常 |
| 真实数据源 | `GET /auth/me` + `GET /business/session`；`business.data.company.name/status`、`membership.role/status/is_bookable`、`legacy_access_available`。前端 `api/business.ts:5-14,21-23,49-53`；服务端 `services/companies.py:163-184` |
| 优先级 | P0，上下文固定在主内容之前，保持单行或短行，无大图与 KPI |
| 精确点击路由 | 公司状态文字 `/company/status`；company_admin 的“预约资格设置” `/company/members`；photographer/staff 的资格问题提示联系管理员，不制造设置入口 |
| 空状态 | 有效公司数据未确认时显示核验状态，不能用“未命名公司”开始查企业数据；仅历史用户显示“本人历史工作”，入口 `/orders` |
| 无权限状态 | 401 按现有会话失效流程；403 / session 错误呈现权限核验失败与重试；公司或成员失效进入 D5，撤下企业任务内容 |

### D1：公司管理员事务提醒

| 必需项 | 规范 |
|---|---|
| 目标用户 | 当前有效 company_admin，包含同时接拍的管理员本人 |
| 用途 | 暴露两类可处理问题：待加入成员；本公司没有可预约摄影师，导致 pending 预约暂不能确认分配。**目录为空不等于客户不能提交预约**，客户仍可不指定摄影师提交 |
| 真实数据源 | `GET /company/members` 过滤 `status==='pending'`；`GET /companies/{company_id}/photographers` 判断实际共享目录是否为空。`api/business.ts:27-29,42-47`；服务端 `api/v1/companies.py:104-122,147-157`。不靠会员字段推测用户账号是否 active，目录才是可被分配的实际集合 |
| 优先级 | P0，目录为空且存在待确认预约时作为首要阻碍；其余成员待审为窄幅提醒，不能盖过实际待确认预约。没有事务不占位 |
| 精确点击路由 | 两类提醒均到 `/company/members`；该页支持真实激活/预约资格设置。当前成员页不读取 `?status=pending` 或锚点，不写尚不存在的过滤/定位路由；进入后仍显示真实全列表 |
| 空状态 | 成员加载成功且没有 pending：隐藏待审提醒；目录成功且空：准确显示“暂无可分配摄影师，请在成员页开放管理员或摄影师的客户预约资格”；没有 pending 预约时它是准备提示，不是故障警报 |
| 无权限状态 | 非 company_admin 不发 `/company/members` 请求且不显示人数；403 立即撤下提醒并刷新 session；目录错误单独显示“暂无法核验可分配摄影师 / 重试”，不得等同无人可分配 |

成员列表最多 500，目录最多 100，详见第 6 节。允许展示“已载入成员中有 N 位待审核”，不允许未加范围地称“N 位全部待审核成员”。资格开关继续在成员页保存，不在首页增加第二套 mutation 或静默开启本人。

### D2：待确认预约任务 / 预约动态

| 必需项 | 规范 |
|---|---|
| 目标用户 | company_admin、photographer；staff 使用只读版本 |
| 用途 | 显示当前可见的 `pending` 预约，让有写权限的人进入详情核对并确认；管理员分配本公司可预约摄影师，摄影师仅接受本人。staff 了解待确认情况，不承担确认任务 |
| 真实数据源 | `GET /bookings` 的当前授权返回集，筛 `status==='pending'`；`id/shoot_type/preferred_date/location/photographer_id`。`api/bookings.ts:3-17,32-35`；后端 `api/v1/bookings.py:37-44`；租户范围 `services/tenancy.py:34-54` |
| 优先级 | P0 主任务；最多 3 条紧凑行。存在可确认预约时位于订单队列之前；“未指定 / 意向摄影师 #ID”、日期与地点只展示真实已有字段，不假造摄影师姓名、预约价值、逾期天数 |
| 精确点击路由 | 每行唯一主要操作到 `/bookings/{booking.id}`，文字“核对并确认”或 staff 的“查看预约”；尾部“查看全部预约”到 `/bookings`。不使用尚未实现的 `/bookings?status=pending`。**分配与确认唯一操作位置冻结为预约详情 `/bookings/{booking.id}`**；首页与预约列表只显示状态及进入详情，不直接 PATCH、不放摄影师选择器。P0 将既有 `BookingConfirmation` 从首页和预约列表移出，保留在预约详情并沿用现有授权、目录核验、错误与失效刷新逻辑 |
| 空状态 | 成功且 pending 为空：“暂无待确认预约”；已有其他状态预约时可进入 `/bookings` 查询；首次有效公司无记录时提示客户从原生客户端发起预约。staff 文案不要求其邀请/确认客户 |
| 无权限状态 | staff 无确认控件；失效公司转 D5；403 不显示 0 项，不拿旧缓存继续派发动作。单条在跳转后无权限由详情说明并返回 `/bookings`；预约已被别人确认则读取新状态，不自动重试写入 |

初始显示 3 条是 UI 摘要，不是服务端分页。不在首页“加载更多”持续展开整份预约管理页，超出的统一在预约页处理。排序 P0 沿用当前 API 的 `created_at desc` 并明确“最近收到”；当前接口没有 SLA，不将“最新”包装成“最紧急”。

### D3：需推进的订单

| 必需项 | 规范 |
|---|---|
| 目标用户 | company_admin、photographer；staff 不显示具有写意图的本模块，使用 D4 |
| 用途 | 只呈现业务阶段明确可由 B 端推进的订单，一单一行、一个主要 CTA；状态推进仍在原订单页面完成，首页不推进状态机 |
| 真实数据源 | `GET /orders`；`id/booking_id/company_id/photographer_id/status/updated_at/created_at`。`api/orders.ts:4-14,27-30`；后端 `api/v1/orders.py:33-40`；状态导航已有 `utils/orderWorkflow.ts:14-34`。不为首页逐单请求照片、分析结果、timeline 或 rendition |
| 优先级 | P0 主任务，最多 4 行。P0 使用明确分组：`WAITING_DELIVERY` → `WAITING_UPLOAD` / `WAITING_REVIEW` → `WAITING_RETOUCH` / `RETOUCHING`；每组内按真实更新时间降序。不声称这是服务端紧急度、客户催办或到期排序；未知状态保守进详情 |
| 精确点击路由 | `WAITING_UPLOAD` → `/orders/{id}/upload`；`WAITING_REVIEW` → `/orders/{id}/analysis`；`WAITING_RETOUCH` / `RETOUCHING` → `/orders/{id}/retouch`；`WAITING_DELIVERY` → `/orders/{id}/delivery`。订单标题 `/orders/{id}`；尾部 `/orders?stage=active`，此目标是所有进行中订单，文案不得称“其余待办” |
| 空状态 | 当前授权成功但没有这些状态：“当前暂无需要你推进的订单”；有等待中订单时继续显示 D4；没有订单则说明确认预约后生成订单，不把未读取/失败说成零 |
| 无权限状态 | 使用当前 membership 能力；staff 或公司失效立即撤掉写 CTA。本人 NULL-company 历史订单例外逐单核验。详情/写页 403 后留出返回订单与刷新权限入口，禁止尝试另一个接口绕过 |

这套优先级是 P0 的确定性导航规则，目的是让“待正式交付”等明确任务可见，不是给所有订单估算商业价值。不能用状态标签推断预览已上传、文件齐全或客户确认已完成；正式交付继续经过原交付检查与明确确认。

### D4：等待与安排 / staff 公司工作动态

| 必需项 | 规范 |
|---|---|
| 目标用户 | company_admin / photographer 的低优先级观察区；staff 的主要只读工作区 |
| 用途 | company_admin / photographer 观察 `CONFIRMED`、`WAITING_SHOOT`、`ANALYZING`、`WAITING_SELECTION`、`WAITING_CLIENT_CONFIRM`；staff 查看当前授权全部 active 订单。明确谁需要后续动作，避免把等待客户包装成可代客户办理的按钮 |
| 真实数据源 | 与 D3 共享同一 `GET /orders`，不得重复请求。可用已获取 `/bookings` 按 `booking_id` 关联拍摄安排；关联不到就不显示日期，绝不以 `created_at` 代替拍摄日。`OrderResponse` 自身不含拍摄日期/客户姓名/订单金额 |
| 优先级 | P0 保留较轻的文字列表，最多 3 条；staff 首要区最多 4 条。与 D3 去重。P0 保留最近更新排序，不宣称已实现日历或今日拍摄提醒 |
| 精确点击路由 | 默认“查看进度” `/orders/{id}`；有写权限的 `WAITING_SELECTION` 可用只读选片状态 `/orders/{id}/selection`；staff 始终 `/orders/{id}`。`WAITING_CLIENT_CONFIRM` 仅查看状态，不提供客户确认 CTA，不宣称现有 C 端修图确认链已可达。尾部 `/orders?stage=active` |
| 空状态 | 成功无观察订单：“暂无等待或已安排的进行中订单”；staff 无 active 但有历史记录：“暂无进行中订单，可在订单列表查询记录”，入口 `/orders` |
| 无权限状态 | staff 不渲染上传/分析/修图/交付库链接，不因全局 photographer 角色读可导出成品；403 不继续保留旧公司动态。单条详情失效不触发整页假空态 |

`PENDING_CONFIRM` 及未来未知 Order 状态不自动插入写任务：保守展示当前服务端状态并到 `/orders/{id}` 核对。`DELIVERED / ARCHIVED / CANCELLED` 不进 D3/D4；它们在 `/orders?stage=finished` 查询。

### D5：公司/成员状态替代首页

| 必需项 | 规范 |
|---|---|
| 目标用户 | 无可用公司权限的 B 用户；包括 pending/rejected/suspended 公司和 pending/rejected/disabled 成员；保留历史例外 |
| 用途 | 给出实际阻碍、审核说明和合法下一步，用户不必面对一张所有数字为 0 的经营看板。pending 公司等待平台审核，approved 公司中的 pending 成员等待本公司管理员审核；两者不得混称 |
| 真实数据源 | `GET /business/session` 中 `company.status/review_reason`、`membership.status`、`legacy_access_available`；已存在 `CompanyStatusPage.tsx:10-38`；重新申请条件已有真实判断 `:18-19` |
| 优先级 | P0，替代企业 dashboard；不挂载租户订单、预约、成员查询 |
| 精确点击路由 | `/company/status` 内“刷新审核状态”执行 GET session；公司/成员允许重新申请时使用既有申请表。本人历史记录入口 `/orders`。获批后“进入企业工作台” `/dashboard`；不假设存在在线客服、提交材料或站内消息接口 |
| 空状态 | 无 membership 时显示现有创建/加入申请表；pending 显示等待哪一方审核；公司 rejected 时显示真实 `company.review_reason`；成员 rejected/disabled 没有成员拒绝原因字段，不能借公司的历史说明充当其原因；suspended/disabled 提示联系相应管理员，不擅自显示可恢复按钮 |
| 无权限状态 | 401 回登录；session 403/网络失败显示核验失败与重试，不把失败当未申请来提交第二次。历史标志仅提供历史入口，不解锁本公司数据；平台 admin 仍转 D6 |

### D6：平台公司审核首页

| 必需项 | 规范 |
|---|---|
| 目标用户 | 服务器核验的 global admin / platform_admin；`company_admin` 不进入 |
| 用途 | 处理公司入驻，通过/拒绝与暂停/恢复沿用当前业务页；首要任务是 pending 公司审核，不新建全平台经营看板 |
| 真实数据源 | `GET /platform/companies?status=pending`，切换筛选使用真实 status；`Company` 数据。`api/business.ts:36-40`、`PlatformCompaniesPage.tsx:9-24`；后端 `api/v1/companies.py:125-144` |
| 优先级 | P0，`/platform/companies` 默认 pending 就是平台首页。审核表单不复制到另一个 dashboard，不新增平台“待审核总数”请求 |
| 精确点击路由 | `/platform/companies`；当前同页筛选与审核，暂不存在 `/platform/companies/:id` 详情或 URL status 筛选。通过/拒绝提交观察到的 `expected_status`，拒绝原因必填，409 先刷新当前状态 |
| 空状态 | 成功且 pending 返回为空：“暂无待审核公司”，保留真实状态筛选；列表正好 500 条时必须说明可能截断，不能声称没有其他公司 |
| 无权限状态 | 非 admin 不发请求且保留现有跳转；平台权限核验失败显示错误，不能渲染 company_admin 的审批控件；403 刷新 session，401 按会话失效处理 |

## 5. 精确路由与能力约束

| 现有落地能力 | 证据 | 首页使用约束 |
|---|---|---|
| 预约列表与详情 | `frontend/src/App.tsx:44-51`；`pages/business/BookingsPage.tsx:9-14` | 列表没有 URL status 筛选；当前列表仍内嵌确认控件，P0 收敛为仅状态与进入详情。详情是唯一核对、分配与确认位置。首页不造可复制到客户的“预约邀请”链接 |
| 成员页 | `frontend/src/App.tsx:42`；`pages/business/CompanyMembersPage.tsx:15-33` | 有真实激活/拒绝/停用及独立 bookability；没有成员详情路由/待审 URL 筛选。创始管理员的预约开关不改变身份 |
| 订单筛选 | `frontend/src/pages/photographer/OrdersPage.tsx:13-31` | 仅 `stage=all|active|delivery|finished`；`delivery` 对应 `workflow.group==='delivery'`，当前即 WAITING_DELIVERY。不新增 `?todo=...` 或单个 status 参数 |
| 写工作区 | `frontend/src/App.tsx:77-104`、`:35-36`；`components/business/BusinessRoute.tsx:19-32` | upload/library/light-table/editor/analysis/retouch/成品库有 write 门禁；首页 CTA 必须先做能力判断，不能依赖落地页拒绝来构成正常流程 |
| 客户选片状态 / 交付页 | `frontend/src/App.tsx:107-121`；`pages/photographer/OrderDetailPage.tsx:75-93` | selection 是 B 端状态读取；正式交付在 delivery 页检查确认。`ready rendition` 与 `DELIVERED` 不等价 |
| 主导航 | `frontend/src/components/Layout.tsx:43-54,60-73` | 平台仅公司审核；企业有工作台/预约/订单，有写权限才有交付库，管理员才有成员。首页任务 CTA 承接具体对象，不再复制一整排导航大卡 |

`workflowFor` 当前是“状态导航提示”，不是权限模型：见 `frontend/src/utils/orderWorkflow.ts:13-34`。P0 可为首页任务行增加能力判断，复用同一状态标签与既有路径；不能用状态 helper 取代服务器授权。现有 `hasBusinessWriteAccess` 只给粗粒度 UI 能力，最终仍依赖真实 Order 的公司/本人归属。

## 6. 数据来源、计数、分页与时效的真实语义

| 接口 | 当前服务端实际行为 | 可说什么 / 不能说什么 |
|---|---|---|
| `GET /business/session` | 读取当前成员与公司；admin 的 company/membership 为 null；历史标志只检查是否有本人 NULL-company Order。`services/companies.py:163-184` | 可说当前核验身份与公司状态；不把 null 当服务器错误，不把历史标志当公司授权 |
| `GET /bookings` | `business_scope` 后按 created_at desc `.all()`；无 limit/offset/cursor/total。`api/v1/bookings.py:37-44` | 本次成功响应中的 pending 数是当前授权返回数；不是商业全平台统计，也不保证“此刻实时”。首屏 3 条是本地裁剪 |
| `GET /orders` | `business_scope` 后按 created_at desc `.all()`；前端再按 updated_at 排序。`api/v1/orders.py:33-40`，`DashboardPage.tsx:25` | 可说“本次已加载 N 个进行中订单”；company_admin 可能混有本人历史订单，应区分公司 / 本人历史。前端 4/12 条与“加载更多”都是本地显示裁剪，无服务端分页 |
| `GET /company/members` | 同公司管理员权限，membership ID asc，**最多 500**；无游标/total/has_more。`api/v1/companies.py:147-157` | N 是已载入的 pending 人数；总记录达到 500 时提示“最多显示 500 位成员，待审核数量可能不完整”。不能用当前成员页补齐，因为该页同样只取此接口；少于 500 才可判定本次返回未触及硬上限 |
| `GET /companies/{id}/photographers` | approved 公司；active、bookable、全局摄影师且用户 active；User ID asc，**最多 100**；无 total。`api/v1/companies.py:104-122` | 成功返回空可判断当前目录无可分配对象；非空不必显示人数。达到 100 表示可能截断；不能从成员列表的 is_bookable 数直接计算“可预约摄影师总数” |
| `GET /platform/companies?status=` | ID desc，**最多 500**，无游标/total/has_more。`api/v1/companies.py:125-134` | 若显示数值，称“已载入 N 条待审申请”；500 时不声称“全部”。P0不增加虚构统计 API；该规模瓶颈作为后续接口议题 |
| `GET /companies` | 公共获批公司目录有 q、limit 1..100、offset 0..10000，未返回 total。`api/v1/companies.py:76-89`；前端 `searchCompanies` 固定 limit100，无自动翻页，`api/business.ts:24-26` | 仅用于现有申请加入/原生客户目录，首页不拉取目录计算“公司数量” |
| `GET /renditions?state=ready&limit=50` | 当前授权 Order scope；按 rendition ID desc，`after` 为小于某 ID，返回裸数组、无 total。`api/v1/photo_renditions.py:30-52`；前端 `api/photoRenditions.ts:25-29` | 第一项只是最高 ID 的 ready 版本，并非按 ready 完成时间 / updated_at 排的最近交付；50 条不是总成品数，更不是已交付照片数量。P0从首页移出 |
| `GET /orders/{id}/photos/catalog?limit=50` | cursor / has_more；当前 `OrderWorkItem` 仅取首段，用 `N+` 表示还有。`api/photoCatalog.ts:8,20-26`、`OrderWorkItem.tsx:16-24` | 首段有 hasMore 只能说“已载入 50 张，仍有更多”，不是照片总数。首页 P0 不需要照片数与封面，取消逐卡请求；订单列表可保持原边界 |
| `GET /todos` | 仅当前 assignee；订单关联再查 business_scope；按创建时间 desc `.all()`，无过滤/分页/total。`api/v1/todos.py:20-31` | 是本人任务记录，不能当公司任务总览；`due_date=null` 不表示已逾期；P0不把它计入任务角标 |

数据未成功读取、无权限、返回空、已加载部分是四种独立状态。不得统一显示 0。API 返回时间没有全局数据快照版本，多个查询分别成功也不构成同一事务快照；header 仅显示“最近刷新 HH:mm”（对应客户端成功拉取时间），不能写“实时同步”。

## 7. 为什么 P0 不直接把 todos 作为唯一任务中心

服务端已有 todo 表与 GET/PATCH，但当前前端没有 todo adapter 或页面消费：`rg` 对 `frontend/src` 未发现 todos 接入。字段只有 `assignee_id/order_id/type/title/due_date/done/created_at`（`backend/app/schemas/todo.py:8-16`），没有 company_id、服务器给定 action_route 或关联业务版本。

`backend/app/api/v1/orders.py:24-30,90-103` 在若干状态转换时创建 TodoItem；本轮读取源码未见自动完成历史任务、按 order/type 去重或状态过期标记。其 `publish_selection` 标题“发布客户选片集”和当前 `WAITING_SELECTION` 的“等待客户选片”导航语义也不能直接等同。因此 `done=false` 可能只是旧记录未勾选，不能可靠证明 Order 当前还需要那项操作。公司管理员也只能读取自己 assignee 的 todo，而不是本公司其他摄影师 todo。

P0 使用 Order.status 推导下一步，首页每个订单最多一行，避免同时显示 todo 行、订单卡与成品摘要三次。Todo 保持后端现状，不在本轮补写 done、不迁移、不造数据。后续如要接入，必须单独审查生命周期、状态过期处理、公司聚合权限、空 order_id 的落点以及分页；在这些问题解决前不能宣称已有“完整任务中心”。

## 8. 加载、错误、权限变化与刷新规范

1. **先核验身份和公司，再读对应数据。** 保留 `/auth/me` 与 `BusinessRoute` 门禁。session 初次读取 loading 时只显示“正在核验公司权限”，失败显示可重试错误；不先闪现企业数据。成员查询只对有效 company_admin 启用。平台与公司状态替代首页不挂 dashboard 查询。
2. **独立模块加载，错误局部呈现。** 预约失败不能抹去成功订单；订单失败不能生成“暂无工作”；成员请求失败不能显示“0 位待审”；目录失败不能显示“无人可预约”。没有旧成功数据时显示简洁文本/行级占位；不为加载放置带数字的伪卡片。
3. **保留读取时间，拒绝失效动作。** 本轮现状：session `staleTime=15s`、focus 重新读取、retry=false（`useBusinessSession.ts:9-15`）；首页 bookings/orders 未覆盖 Query 默认策略（`DashboardPage.tsx:22-23`，`App.tsx:28`），没有轮询；最近成品禁 focus 刷新（`RecentRenditionSummary.tsx:11-12`）。这些不是实时保证。P0显式规范：进入/重新聚焦时重验 session 并重取已显示任务；可见“刷新”只重放 GET，展示每块最后成功读取时间；不轮询、不自动重放确认。
4. **旧数据与失败分开。** 同一已核验公司权限下，暂时网络失败可显示旧成功列表，但必须标记“更新失败，显示 HH:mm 数据”；写入口先恢复身份/关键状态核验再操作。session 无法重新确认权限时不继续执行写入。若响应为 403、成员被停用或公司暂停，撤下该范围的缓存展示和 CTA，进入公司状态/权限说明；不能仅留一条 Toast。
5. **区分不同错误。** 401 沿用现有拦截与登出（`api/client.ts:28-43`）；403 给权限变化说明并重验 session；404 单条记录不可用；409 说明已变化、读取最新状态，不自动再次确认；429 遵循真实 Retry-After；503/超时为暂不可用。UI 不暴露 token、手机号或内部异常栈。
6. **查询和能力随当前范围变化。** 当前 bookings/orders key 只有 user ID；当前 `AuthQueryBoundary` 在 token/user/全局角色变化时取消并清缓存（`AuthQueryBoundary.tsx:28-32`），未专门跟随同 token 的 membership/company 变化。P0 必须在 session 的 company ID、member status/role、company status 发生变化时取消旧范围查询并使旧数据失效；确保重新取数前不沿用旧公司权限/动作。实现可采用统一 scope key 或集中失效，需同时覆盖共享列表，不能只改首页 key 造成其他页旧缓存残留。
7. **保存后的同步沿用既有机制。** 预约确认成功已 invalidate bookings/booking/orders（`BookingConfirmation.tsx:19-21`）；成员保存已 invalidate members/photographers/session（`CompanyMembersPage.tsx:16-23`）。首页新提醒必须消费相同 key / scope 约定，不另建一套无法被刷新到的副本。失败保留用户表单输入的逻辑继续在原业务页负责。
8. **时区和未知时间。** 仅日期的 preferred_date 按业务日期展示，不凭客户端时区移成另一天；更新时间显示日期并可查看原始完整时间。非法/缺失时间显示“未记录”，不以今天补齐；`created_at` 不能代替拍摄、交付或完成日期。

## 9. P0 最小实施范围与保留能力

| P0 改动 | 允许的最小方式 | 保留与验收重点 |
|---|---|---|
| 首页按角色给任务 | 在现有 Dashboard 中读取已存在 session，使用紧凑任务行替代首页图片卡；保持原订单列表和工作卡组件 | company_admin / photographer / staff 主任务不同；平台和待审用户仍走现有专用页 |
| 管理员事务提醒 | 复用 `listMembers`、`listPhotographers`，只在有权限时请求；明确 500/100 截断语义 | 无新 API、无假人数、无静默预约开关；目录为空时提醒可以开放管理员本人，身份不变 |
| 首页任务去重 | 同一 orders 响应按明确状态分 D3/D4；移出最近成品/结束订单模块；入口仍在主导航和订单筛选 | 每单最多一行；保存成品、正式交付、客户确认继续各自原有状态边界 |
| 点击落点与只读能力 | 首页/预约列表仅状态与进入预约详情，确认和分配控件仅在详情；staff 订单进只读详情；修正无有效公司但 legacy=true 时跳过逐对象前端核验的条件，有写权限才进既有写页面 | 预约确认/分配、上传、分析、选片状态、修图、正式交付、历史读取路径均保留；后端逐对象授权不放宽，不重建业务工作流 |
| 数据反馈 | 增加局部更新时间、GET 刷新、403/session 变更清理旧范围；截断提示只在实际触及上限时出现 | 页面不新增 stats 聚合、日历、客户姓名批量查询、收入、团队绩效或通知系统 |

P0 不要求后端新增 `/dashboard/stats`、批量照片计数、全公司任务聚合或新增业务实体。已存在但有规模限制的接口在文案中暴露准确范围；要支持超过成员/公司硬上限的完整管理，应独立批准分页合同及后续实现，不能以文案假装解决。若未来性能要求禁止 `bookings/orders .all()`，应先设计分页/过滤合同，再调整首页计数；此次规范不假设该合同已经存在。

## 10. 后续实施验收清单（尚未执行）

- 每种有效角色的首屏有且只有当前能力对应的主任务；company_admin 同时接拍不丢公司管理，也不被强制降级为 photographer。platform_admin 进入真实公司审核页；待审/暂停用户进入有解释和下一步的状态页。
- staff 首页不存在上传/分析/修图/成品库/确认预约 CTA；逐个点击只读入口能到已授权详情。本人 NULL-company 例外与公司订单分别验证，不能由历史标志泛化权限。
- 专门核验“无有效公司 + legacy_access_available=true”不会跳过前端对象检查，且租户订单/他人历史订单均不能因该标志显示写入口；后端逐对象拒绝行为保持不变。首页和预约列表均不存在分配/确认表单，唯一操作位于预约详情，仍有真实目录、权限与并发冲突校验。
- 待确认预约为 0 / 1 / 多于 3；订单需推进 / 全等待 / 全终态 / 无记录分别有准确状态；不能因订单或预约任一失败误显示首次使用空态。
- 成员 0 pending / 有 pending / 返回 500；摄影师目录 0 / 非空 / 100；平台公司 0 / 500 均说明真实范围。当前无分页的接口不声称“已查看全部”或“企业实时总数”。
- 核验每个实际 CTA 路由；不接受 `?status=pending`、虚构详情路径、返回不存在页面作为通过。确认预约发生并发 409 时不重复创建 Order，首页只读刷新后反映新状态。
- 网络慢、局部失败、401、403、409、重聚焦、成员被停用、公司暂停、token 切换分别检查。旧身份与旧公司数据不得闪现；失败不得降为数字 0。
- 桌面与移动端、浅色与深色检查真实页面层级、文字溢出、键盘焦点和点击目标；没有等面积模块墙、巨大欢迎 Banner 或重复导航。截图、API 读回、DOM、工程检查分别记证，不能互相替代。

## 11. 需保持为未知或后续议题的项目

- 当前接口没有营收、支付、成交额、转化率、客户数量、排期容量或 SLA 数据；本规范不放这些数字，也不根据 Booking/Order 数推算。
- `WAITING_CLIENT_CONFIRM` 的状态存在，不代表 C 端修图确认入口可达。本轮不修复或掩盖该链路，不以“客户去确认”按钮或自动推进来填补；首页只给 B 端查看当前状态，链路缺口由独立审计说明。
- 当前 Order 不携带客户姓名、拍摄日期、公司成员显示名、任务到期时间、正式完成时间。可用已授权 Booking 关联日期，但不为首页逐单新增请求或假造字段；优先级不称“逾期”。
- 平台/成员列表缺分页与截断元数据，目录缺完整总量，todos 缺可靠任务生命周期。接口后续议题不能伪写为已有能力。
- 当前源码行为、旧浏览器验证和真实用户确认只支持各自证据；新首页尚未实现，尚无本轮截图确认、交互验证或发布结论。
