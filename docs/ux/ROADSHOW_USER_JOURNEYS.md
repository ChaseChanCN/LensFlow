# Roadshow 三条用户全旅程与状态边界

审计日期：2026-11-03。本文是源码核对后的 UX 架构与交互设计输入，仅新增本文档；没有改 UI、API、数据库、服务器或部署配置，没有执行注册、审核、预约、上传、选片、修图、交付等业务写入，没有运行本轮业务闭环。浏览器证据由本轮主审计另行记录，本文不将源码可达性描述为浏览器已通过。

已先阅读根目录 `ROADSHOW_B2B2C_HANDOFF.md`、`ROADSHOW_BOOKABILITY_FIX.md`、`ROADSHOW_API_CONTRACT.md`。下文“当前”表示本地源码；交接记录中的既有部署、用户确认和历史隔离验收只保留其原边界。真实照片处理至正式交付、Harmony 真机、第二位真实 B 员工等仍不能由本文推定完成。

本轮浏览器产物另见 `docs/ux/evidence/browser-manifest.json`，以该清单实际记录为准；角色页面的合成只读回放标记为 `RENDER_VERIFIED_SYNTHETIC_READ_ONLY`，不能替代真实云端权限、数据或业务闭环证据。本文提到的原生修图确认缺口只作为外部依赖记录，不纳入本轮 Web UX 实施，不在本轮重写微信或 Harmony 客户端。

## 1. 全旅程的权威对象

| 对象 | 当前权威状态 / 角色 | UX 必须保持的含义 |
| --- | --- | --- |
| 企业身份 | `User.role=photographer` 是 B 账号类别；实际企业角色来自 `CompanyMembership.role=company_admin / photographer / staff` | “公司管理员”不是平台 admin，也不意味着不可接拍；管理员可独立开启预约资格。前端不能通过全局角色或 JWT 自行决定公司归属。 |
| 公司申请 | `pending / approved / rejected / suspended` | 创建公司等待平台审核；加入公司等待该公司管理员审核，两种申请不混成一个审批队列。 |
| 成员申请 | `pending / active / rejected / disabled`，另有独立 `is_bookable` | 激活、摄影师角色、可预约是不同条件。创始管理员默认不可预约；开关关闭不撤销既有订单或管理员身份。 |
| 预约 | `pending / confirmed / cancelled` | C 提交的是意向预约，不是已经锁定的拍摄日程；B 确认预约时才原子创建 `Order(CONFIRMED)`。Booking ID 不等于 Order ID。 |
| 订单 | `OrderStatus` 状态机 | 先发布选片、客户提交选片生成修图任务，再修图、客户确认、正式交付；不能根据页面菜单顺序重排领域流程。 |
| 图像草稿 / 成品 | 草稿 revision 与 `PhotoRendition(queued / generating / storing / ready / failed)` | 自动保存草稿、生成私有成品、上传修图预览、正式交付是四种不同效果；私有成品并不自动生成 `RetouchVersion` 或 `Delivery`。 |

权限依据：`backend/app/services/tenancy.py:11-82`；公司与成员状态依据：`backend/app/services/companies.py:52-103,187-337`；订单状态依据：`backend/app/services/order_state.py:12-72`。当前 Web 路由以 `frontend/src/App.tsx:33-124` 为准；未挂路由的旧 `pages/client/*` 源文件不是现行客户入口。

## 2. 旅程 A：创建公司 / 加入公司 → 审核 → 获得工作权限

```mermaid
flowchart TD
  R[企业注册 /register] --> C{创建或加入}
  C -->|create| CP[公司 pending<br/>创始 company_admin pending<br/>默认不可预约]
  C -->|join 已审核公司| JP[成员 pending / staff / 不可预约]
  CP --> P[平台 /platform/companies]
  P -->|通过| CA[公司 approved<br/>创始成员 active]
  P -->|拒绝| CR[公司 rejected<br/>创始成员 rejected]
  CR -->|创始人修改并重新提交| CP
  JP --> M[本公司管理员 /company/members]
  M -->|激活摄影师或员工| JA[成员 active]
  M -->|拒绝| JR[成员 rejected]
  JA -->|停用非管理员成员| JD[成员 disabled]
  JR -->|成员重新申请加入| JP
  JD -->|成员重新申请加入| JP
  CA --> W[企业工作区]
  JA --> W
  W -->|平台暂停公司| S[公司 suspended<br/>租户工作权限暂停]
  S -->|平台恢复| W
  CA --> B[管理员自行设置允许客户预约]
```

| 阶段 / 当前入口 | 当前 API、状态与角色 | 下一动作与完成后去向 | 当前返回路径 / 建议补足 | 禁止与错误解释 |
| --- | --- | --- | --- | --- |
| A1 新 B 注册 `/register` | `POST /auth/sms/codes`；`POST /business/register` 携带 `mode:create` + 公司资料，或 `mode:join` + `company_id`。两者和 OTP 消费、身份创建在同一事务中完成。 | 注册成功当前进入 `/company/status`。create 展示“等待平台审核”；join 展示“等待公司管理员核验”。 | 公共注册页已有登录入口；后续状态页作为稳定申请入口。 | 不接受注册时自选全局角色；已有手机号身份 409，不可把 C 身份转为 B。目录只提供 approved 公司；短信失败沿既有错误处理，不新增发送重试策略。 |
| A2 创建公司待审 `/company/status` | `GET /business/session` → 公司 pending，创始成员 pending/company_admin/false。已有 B 入驻可用 `POST /business/company`。 | 当前只有“刷新审核状态”；平台独立会话审核。获批后状态页显示“进入企业工作台”到 `/dashboard`，不会自动开接拍。 | 当前页面无单独“返回工作台”给待审用户；全局导航受 BusinessRoute 门禁。建议显示固定“申请状态”当前位置与可用的退出入口。 | 同时只能有一个 pending/active 成员关系；重复公司名、已有有效申请返回 409，不能引导反复注册。 |
| A3 平台审批 `/platform/companies` | 平台 `admin`：`GET /platform/companies`；`PATCH /platform/companies/{id}/review` 带 `expected_status`。pending→approved 与创始成员激活同事务；pending→rejected 同步拒绝创始成员。 | 通过后留在审批列表并刷新；申请人刷新状态后进入企业工作区。拒绝时申请人看到原因。 | 当前是独立平台工作区，不通向摄影师媒体工作区。建议列表保留筛选与审核对象上下文。 | 拒绝原因必填；过期状态或非法转换 409 时刷新当前审批结果，不能把旧卡片状态当作成功。公司管理员不能代平台审批。 |
| A4 创始申请被拒 `/company/status` | 自己 rejected 公司才能 `POST /business/company/resubmit`；公司与创始成员回 pending，保留审核审计。 | 修改公司资料后重新申请；当前成功文案“申请已提交，请等待审核”，原页刷新。 | 当前 `resubmit=true` 隐藏加入/创建切换；是重新提交原公司，不应显示成“注册另一位管理员”。 | 不删除旧拒绝记录；approved/suspended 公司不能通过该入口自助恢复。 |
| A5 加入已审核公司 `/register` 或 `/company/status` | `POST /business/join`；成员 pending/staff/false。已登录 B 没有成员关系或 rejected/disabled 时可申请。 | 等待本公司管理员；管理员在 `/company/members` 激活并选择 staff 或 photographer，允许接拍时另检查 bookability。 | 当前状态页有“刷新审核状态”；激活后显式进入 `/dashboard`。 | “加入”不新建公司、不授予管理员；本公司已经有 active/pending 申请时 409；公司暂停或未审核不能加入。 |
| A6 公司管理员审核成员 `/company/members` | `GET /company/members`；`PATCH /company/members/{membership_id}`。pending→active/rejected；active→active/disabled。员工 API 仅允许 photographer/staff。 | 激活后留列表并刷新；角色与预约资格变更同时刷新目录/session。staff 进入只读企业工作区；photographer 获得本人授权工作权限。 | 当前由 Layout 导航进入，没有逐行详情返回流。建议保存成功信息说明“角色”“是否可预约”两项结果。 | 创始 company_admin 不可通过员工接口降权/停用；staff 不可预约；被拒/停用成员不能直接再次激活，先由本人重新申请。 |
| A7 被拒 / 被停用成员 `/company/status` | `POST /business/join` 重新申请；同公司已有记录重置 pending/staff/false/approved_at=null。 | 重新选择公司并等待审核；原摄影师权限不会自动恢复。 | 当前状态页可重新申请；历史 NULL-company 自有订单例外仍可通过“查看历史订单”。 | 当前状态页同时允许 create 或 join（创始 rejected 的 resubmit 分支除外）；若业务期望只重新加入，应作为产品决策，不能在设计中虚构后端限制。 |
| A8 公司暂停 / 恢复 | 平台 approved→suspended、suspended→approved；`GET /business/session` 仍可读本人状态；`active_membership` 要求公司 approved。 | 被暂停成员看到公司暂停及审核说明；恢复由平台完成，成员刷新状态再进入工作区。 | 固定回 `/company/status`，保留退出与刷新；不能提供“自己解禁”。 | 暂停阻断租户业务与新预约；JWT 未过期也不能绕过。显式历史 NULL-company 归属例外不能被误改成自动公司认领。 |
| A9 管理员接拍资格 `/company/members` | `PATCH /company/members/{membership_id}/bookability`，严格 `{is_bookable:boolean}`；仅有效同公司管理员修改 active 的 photographer/company_admin，含自身。 | “允许客户预约”→“保存预约设置”；保存刷新成员、共享摄影师目录、session。开启后可用于 C 选择和 B 分配；关闭后既有 Order 仍保留。 | 当前就在管理员成员卡片；建议从“无可预约成员”提示提供 `/company/members` 直接链接，并返回原预约。 | 不是修改全局角色；不是把管理员降级摄影师；未激活 409、staff 422、跨公司 404、无管理员权 403。错误保留待保存输入。 |

证据：注册跳转 `frontend/src/pages/auth/RegisterPage.tsx:17-35`；创建/加入字段 `frontend/src/components/business/CompanyChoiceFields.tsx:8-27`；状态页 `frontend/src/pages/business/CompanyStatusPage.tsx:18-38`；平台页面 `frontend/src/pages/business/PlatformCompaniesPage.tsx:14-24`；成员界面 `frontend/src/pages/business/CompanyMembersPage.tsx:15-33`；创建/加入/重新申请/审核 `backend/app/services/companies.py:38-155,187-337`；API 路由 `backend/app/api/v1/companies.py:34-175`。

**A 的边界设计：**公司状态与成员状态必须同时出现，审核主体写清“平台”或“本公司管理员”。将“成员可用”与“可接新预约”分开表达。`BusinessRoute` 已对 client、平台、待审与 staff 写页面分别拦截，设计应复用该门禁，而不是把进入工作区当作升权操作（`frontend/src/components/business/BusinessRoute.tsx:19-32`）。

## 3. 旅程 B：原生客户预约 → 公司待办 → 预约详情 → 分配 → Order

```mermaid
flowchart LR
  C[C 微信 / Harmony 预约页] --> D[查 approved 公司<br/>可选本公司可预约成员]
  D -->|公司必选 / 摄影师可跳过| BP[POST /bookings<br/>Booking pending]
  BP --> BL[B /bookings 或工作台待确认预约]
  BL --> BD["/bookings/:bookingId"]
  BD --> AS[公司管理员分配可预约成员<br/>摄影师仅接受本人]
  AS --> CF[PATCH confirm<br/>CAS + 同事务创建Order]
  CF --> O[Booking confirmed<br/>Order CONFIRMED]
  O -. 当前缺显式完成后入口 .-> OD["/orders/:orderId"]
```

| 阶段 / 当前入口 | 当前 API、状态与角色 | 下一动作与完成后去向 | 当前返回路径 / 建议补足 | 禁止与错误解释 |
| --- | --- | --- | --- | --- |
| B1 C 搜索工作室：微信 `/pages/booking/booking`；Harmony `Destination.BOOKING` / `BookingForm` | `GET /companies?q&limit&offset`、`GET /companies/{id}`；仅 approved 公司。原生已有客户认证沿用原流程。 | 选择工作室并阅读介绍、公开电话；再读取该公司的摄影师目录。 | 微信返回上一页，失败回首页；Harmony 保留原导航返回。设计保留表单草稿。 | 公司为空不能提交；未获批/暂停公司不显示。不能把公开目录读取当作已获得 B 权限。 |
| B2 可选摄影师 | 共享 `GET /companies/{id}/photographers`：active 公司成员 + photographer/company_admin + `is_bookable=true` + 账号 active。 | 可选择某人，也可“不指定，由工作室安排”；切换公司清空摄影师选择。 | 留在同一预约表单，返回不产生写入；微信 onShow 重新读取目录。 | 不指定不等于平台自动指派；目录为空仍可不指定提交，企业确认前必须有合格可预约成员。加载失败提供重试或不指定，不假造摄影师。 |
| B3 C 提交预约 | `POST /bookings`，必填 `company_id>0`，`photographer_id` 可 null；`Idempotency-Key` 保留既有语义，服务端预约 pending。 | 成功保留真实 Booking ID，告知“等待工作室确认，意向日期尚未锁定”；客户可看预约详情或预约记录。 | 微信成功后按钮到 `/pages/booking-detail/booking-detail?id=...` 或预约记录；Harmony 成功卡片提供“读取最新详情”，页内另有“查看我的预约”。 | 未知结果不能立即新建重复预约；沿原请求核实/先查本人记录。company/photographer 失效 422，旧幂等键不同请求 409，需说明原操作结果。 |
| B4 B 接收待确认预约 `/bookings` / 工作台 | `GET /bookings` 按持久化公司权限过滤：company_admin 看本公司；staff 只读；photographer 看本人及未分配 pending 本公司预约。 | 当前列表可直接确认，也可点击 `#/拍摄类型` 进入 `/bookings/{bookingId}`。建议工作台同一任务卡用预约详情作为统一入口。 | 列表本身无额外返回；详情当前 `navigate(-1)`。建议详情固定“返回预约管理”并保留来源筛选。 | 未分配历史 `company_id=NULL` 不向全部 B 公开；公司管理员不能认领；不能把 Booking ID 直接拼进 `/orders/{id}`。 |
| B5 B 详情 / 修改 pending 预约 | `GET /bookings/{id}`；`PATCH /bookings/{id}` 仅 pending，保留 shoot_type/contact/date/location/duration/note。 | 保存后原详情刷新、退出编辑；取消编辑只收起表单。后续选择摄影师确认。 | 当前详情“返回”依赖历史栈；直接打开链接时没有固定回预约列表。 | confirmed 不可再用 pending 修改；并发改变 409 应刷新权威状态并保留输入供比较；无权 403 不显示他公司详情。 |
| B6 分配并确认 | `PATCH /bookings/{id}/confirm {photographer_id}`；company_admin 可选本公司合格成员，普通 photographer 仅 self；CAS pending→confirmed，Order 同事务继承 company_id/client_id/摄影师并置 CONFIRMED。 | 当前仅失效预约/订单缓存，停在原列表或详情；**没有成功结果入口指向新 Order**。拟增前端：刷新 `GET /orders`，按 `order.booking_id===booking.id` 找到服务端授权结果，呈现“查看订单 #…”；查找异常时提供重查，不猜 ID。 | 从 `/company/members` 开启资格后应回原预约，再刷新目录；当前无目录时仅文字提醒，没有链接。 | 旧选择关闭预约或成员停用可导致 422；外公司不可分配；重复确认 409 不能二次创建 Order。目录加载失败与目录为空分别解释。 |
| B7 C/B 看到确认结果 | B `GET /orders` / `/orders/{id}`；C `GET /customer/orders` 投影真实 Order 与 booking 摘要。 | B 进入订单工作区；C 在本人订单看到服务进度。 | 订单详情当前固定回 `/orders`；建议同时显示“来自预约 #…”并可回相应预约详情。 | 不把前端提示“已确认”作为 Order 创建证明；以服务端结果读回为准。确认后取消不能再走 booking pending 的取消接口。 |

主仓证据：预约 CAS/Order 创建 `backend/app/api/v1/bookings.py:97-135`；预约修改 `:57-94`；取消 `:138-157`；幂等与公司校验 `backend/app/services/customer_workflow.py:64-110`；B 目录分配与成功处理 `frontend/src/components/business/BookingConfirmation.tsx:17-28`；列表 `frontend/src/pages/business/BookingsPage.tsx:11-13`；工作台待确认预约 `frontend/src/pages/photographer/DashboardPage.tsx:22-42`；详情 `frontend/src/pages/BookingDetailPage.tsx:36-75,106-111`；C Order 投影 `backend/app/api/v1/customer.py:64-128`。

原生源码证据（其他仓库只读）：微信 `C:/Users/Chase/Desktop/LensFlow-Wechat/miniprogram/pages/booking/booking.ts:19-25,63-85,96-108`，`services/bookings.ts:15-27,54-58,120-148`；Harmony `C:/Users/Chase/Desktop/LensFlow-HarmonyOS/entry/src/main/ets/pages/BookingForm.ets:30-49,89-143,157-190`，`state/BookingWorkflow.ets:51-65,110-133`，`navigation/NavigationState.ets:2`。这是源代码能力核对，不是本轮手机操作证据。

## 4. 旅程 C：订单摄影工作流 → 客户确认 → 正式交付 → 归档

### 4.1 不可被导航重排的真实状态顺序

```mermaid
flowchart TD
  B[预约确认原子创建Order] --> C[CONFIRMED]
  C -->|B 开始拍摄| S[WAITING_SHOOT]
  S -->|B 完成拍摄| U[WAITING_UPLOAD]
  U -->|首张上传触发| A[ANALYZING]
  A -->|系统或B状态转换| R[WAITING_REVIEW]
  R -->|B 创建并发布SelectionSet| CS[WAITING_SELECTION]
  CS -->|C CAS提交选片并生成RetouchTask| RT[WAITING_RETOUCH]
  RT -->|B开始修图或上传首个预览| W[RETOUCHING]
  W -->|B提交预览状态| CC[WAITING_CLIENT_CONFIRM]
  CC -->|C反馈| W
  CC -->|C确认修图| WD[WAITING_DELIVERY]
  WD -->|POST delivery 文件及状态同事务| D[DELIVERED]
  D -->|B归档| AR[ARCHIVED]
  W -. C confirm-retouch兼容分支同事务经过待确认 .-> WD
  U -. 授权工具旁路不推进Order .-> E[基础修图 / 草稿 / PhotoRendition]
  W -. 授权工具旁路不推进Order .-> E
  E --> L[私有成品库]
  L -. 仅WAITING_DELIVERY时进入正式交付确认 .-> WD
```

`PENDING_CONFIRM` 是状态机既有枚举及兼容路径；本轮新预约确认实际直接创建 `CONFIRMED`，不能设计成先创建 PENDING_CONFIRM 再确认第二次。取消仅支持状态机允许的早期节点：PENDING_CONFIRM/CONFIRMED 可由 B 或 C 取消，WAITING_SHOOT 仅 B；ARCHIVED/CANCELLED 是终态。状态机 `backend/app/services/order_state.py:29-72`；新 Order 创建 `backend/app/api/v1/bookings.py:125-130`。

### 4.2 每个阶段的当前实现与设计去向

下表 B 写操作均须是当前有效公司管理员或授权摄影师；staff 只读；平台 admin 没有因平台审批获得私有照片/成品像素权限。既有 NULL-company 订单仍以原明确摄影师归属判定。

| 阶段 / 当前页面 | 当前 API 与状态变化 | 下一动作与完成后去向 | 当前返回 / 拟增前端导航 | 禁止与失败解释 |
| --- | --- | --- | --- | --- |
| C1 拍摄准备 `/orders/{id}` | `GET /orders/{id}`、`/timeline`；`PATCH /orders/{id}/status`：CONFIRMED→WAITING_SHOOT（start_shoot），WAITING_SHOOT→WAITING_UPLOAD（shoot_done）。 | 当前状态原页刷新；完成拍摄后主动作变“上传照片”，进入 `/upload`。 | 当前固定“返回订单列表”；建议预约元信息可点回 `/bookings/{booking_id}`。 | 不把“开始拍摄”的按钮标签误读成已经完成拍摄；无权/不存在/地址无效已有分别错误状态。 |
| C2 原图上传 `/orders/{id}/upload` 或订单内 OrderPhotoManager | `POST /orders/{id}/photos`；JPEG，最大20MB并受图像配置约束；处于 WAITING_UPLOAD 时首张上传将订单置 ANALYZING，后台生成每张 AnalysisResult。 | 当前上传后刷新照片；“查看分析结果”到 `/analysis`；也可进入图库、基础修图。 | Upload 固定回订单；分析目前回 Upload。建议始终保留“订单 #…”上下文。 | **当前上传接口没有按订单阶段拒绝所有其他状态**，不能把拟定 UX 阶段禁用写成现有后端强制。删除仅 WAITING_UPLOAD/ANALYZING，且有 rendition 历史原图不能删除。 |
| C3 自动分析 / 人工复核 `/orders/{id}/analysis` | `GET /photos/{photo_id}/analysis`；`PATCH /analysis/{analysis_id}/review {final_decision:keep/exclude/pending}`。后台分析只写结果，不自动把订单改 WAITING_REVIEW；单图复核也不推进订单。 | 当前只可保留/剔除/待定、开基础修图和图库；**无“分析完成/开始复核”订单动作**。拟增前端用现有状态 PATCH 在正确阶段显式进入 WAITING_REVIEW，再进入发布选片准备。 | 当前返回 `/upload`，从订单直达分析仍被带回上传；拟增固定“返回订单”和工具间导航。 | 404 分析结果不代表订单无照片；展示等待/重读而不是伪造结果。不能把每张标记都当作 Order 推进；也不能宣称已有“所有照片已分析完成”强校验。 |
| C4 发布客户选片：当前 `/selection` 只有只读状态页 | 后端已支持 `POST /orders/{id}/selection-set {photo_ids,max_select,expires_at}`；只在 WAITING_REVIEW/WAITING_SELECTION，创建时即发布；若原状态 WAITING_REVIEW 则推进 WAITING_SELECTION。 | **当前已挂 Web 页面没有调用 createSelectionSet 的发布表单**。拟增前端在复核阶段选择本订单照片、额度、有效期并确认发布；成功后进入 `/orders/{id}/selection`。 | 只读页已有固定“返回订单”；未发布空态应给可写 B “准备并发布选片集”入口，staff 解释等待负责人。 | 不直接 PATCH 成 WAITING_SELECTION 代替发布真实集合；不能用选片页让 B 代 C 提交。当前每订单只允许一个 SelectionSet，重复创建409；过期后的重新发布/修改集合不能虚构为已有能力。 |
| C5 C 选片：微信图库/选片复核，Harmony GALLERY/SELECTION_REVIEW | `GET /customer/orders/{id}/selection`；`PUT .../selection` 携 `expected_revision`；`POST .../selection/submit`。校验发布、订单状态、有效期、额度、照片属于本订单发布集合。提交同事务 WAITING_SELECTION→WAITING_RETOUCH + SelectionSubmission + RetouchTask。 | C 在确认页确认提交；B `/selection` 刷新看已提交，订单接着“开始修图”或“查看修图任务”。 | B 当前 `/selection` 回订单；客户遵循现有原生图库/复核返回。建议 B 选片状态页提交后提供“查看修图任务”。 | CAS409 带 current 快照，先读回再处理，不能静默覆盖或生成重复任务。过期/已提交不可编辑；已提交相同结果重试不重复领域副作用。 |
| C6 修图任务 `/orders/{id}/retouch` | `GET /orders/{id}/retouch-tasks`、`GET/POST /retouch-tasks/{task_id}/versions`；预览JPEG/PNG最大20MB。首个预览在 WAITING_RETOUCH 时推进 RETOUCHING；任务置 preview_uploaded。订单页也能 PATCH WAITING_RETOUCH→RETOUCHING。 | 当前 B 上传预览、看版本与客户反馈；无任务时说明“选片完成后显示”。上传后留原页刷新任务/版本。 | 当前 `navigate(-1)`；拟增固定返回订单、从任务跳对应照片编辑，并保留 task_id 上下文。 | **上传 RetouchVersion 不等于 PhotoRendition 保存**；当前编辑器没有把 rendition 直接提交给特定 RetouchTask 的按钮。两条链需明确任务关联，不能在文案中宣称已自动联动。 |
| C7 基础修图 `/orders/{id}/photos/{photoId}/edit` | 读取本订单 photo asset/私有预览、CAS 图像草稿；“保存至交付库”调用 `POST /orders/{id}/photos/{photoId}/renditions`，使用 expected_revision/source_sha256 与 request_id。 | 当前原页显示排队/生成/存储/ready/失败；显式“查看交付库”到订单成品库；不会自动改 Order、提交修图预览或通知客户已交付。 | `from=order` 回订单；`from=library` 回图库或灯箱并保留筛选/比较；默认回 Upload；从 Analysis 的基础修图当前未传来源，回程因此是 Upload。 | 无权、路径/资源不匹配、草稿冲突、源图变化分别处理；未保存修改离开有保护；不能为“更顺”取消 CAS 或把失败当 ready。 |
| C8 提交修图预览供客户确认 | 后端状态机允许 B `PATCH /orders/{id}/status` RETOUCHING→WAITING_CLIENT_CONFIRM；任务版本上传本身没有这步。 | **当前 RetouchPage 只有上传预览/读反馈，没有“提交客户确认”动作**。拟增前端显示当前任务、预览情况，再显式调用既有状态接口；成功留协作页显示等待客户。 | 拟增回订单；等待中可回任务版本/反馈。 | 后端通用状态接口当前并没有全任务齐备校验；设计可以提示缺失预览，但不能把这种提示标成现有后端强门禁。 |
| C9 C 反馈 / 确认修图 | 后端保留 `POST /retouch-tasks/{id}/feedback`，WAITING_CLIENT_CONFIRM 时回 RETOUCHING；`POST /orders/{id}/confirm-retouch`，仅 C，推进 WAITING_DELIVERY。兼容：从 RETOUCHING 调用确认接口时，同事务先记 WAITING_CLIENT_CONFIRM 再 WAITING_DELIVERY；不是 B 代理确认。 | **当前微信与 Harmony 没有修图确认/反馈操作页**，进度文案明确“本版本尚无修图确认操作”。这是外部依赖，当前 UI 完成前不能宣称旅程已通；本轮只记录，不重写原生客户端。 | 未来 C 端需在保留原生身份与授权的前提下完成订单→修图结果→确认/反馈→订单进度；B 只读等待结果，不能补一个 B “客户已确认”按钮。 | 不能因客户入口缺失，直接让 B 跳到 WAITING_DELIVERY；不能把“预览已上传”或“私有成品 ready”当客户确认。确认接口要求存在修图任务。 |
| C10 私有成品库 `/delivery-library` / `/orders/{id}/delivery-library` | `GET /renditions` 或 `GET /orders/{id}/renditions`；状态筛选、分页、ready 预览、失败重试；不推进订单。 | 当前可查版本；订单仅 WAITING_DELIVERY/DELIVERED/ARCHIVED 才显示正式交付管理链接；卡片仅 WAITING_DELIVERY 可交付。 | 订单库固定回订单；全局库切订单保留 query 筛选。建议用户名称统一“成品库”，避免把“交付库”误解已送达客户。 | 不是必经状态；外部本地成片可直接走既有正式交付。ready≠已交付；C 不读取 B 私有 rendition 列表；失败/生成中不能选作交付。 |
| C11 正式交付 `/orders/{id}/delivery` | 仅 WAITING_DELIVERY 且无 Delivery：从 ready rendition 读受保护 blob 后调用原 `POST /orders/{id}/delivery`；或直接上传本地 JPEG/PNG/ZIP≤100MB。后端 CAS + Delivery + Timeline 同事务 WAITING_DELIVERY→DELIVERED。 | 选库内版本先“使用所选成品”再“确认交付客户”；成功当前刷新交付/订单并留页，显示真实文件与交付时间。 | 当前返回依赖 `navigate(-1)`；拟增固定“返回订单”，另保留“返回此订单成品库”。取消确认框只关闭，不写 Delivery。 | 不使用通用状态 PATCH 模拟交付；真实交付要有 Delivery 文件记录。**本地文件路径当前选择后即上传，无额外确认框**，若设计要求一致确认，属于拟增前端交互，不能写成已实现。 |
| C12 收片 / 归档 | C `GET /customer/orders/{id}/deliveries` + `POST /customer/media-grants` + header-only `/customer/media`；仅 DELIVERED/ARCHIVED 可读正式交付。B `PATCH /orders/{id}/archive` 从 DELIVERED→ARCHIVED，并要求已有 Delivery。 | C 获取被授权文件；B 当前交付页可归档，留页刷新；订单已归档仍可读相应记录。 | B 固定返回订单建议同上；C 从收片回本人订单。 | 不能把公开 storage_key、JWT URL 或永久图片 URL替代私有授权；MediaGrant 使用时重新查当前用户/资源权限。通用 Order PATCH 也有归档转换，未来前端应优先沿用专用归档接口保持 Delivery 检查。 |

关键源码：

- OrderDetail 主动作、正式交付专页保护及导航：`frontend/src/pages/photographer/OrderDetailPage.tsx:19-24,68-93,104-115`；`frontend/src/utils/orderWorkflow.ts:13-33`。当前五段导航把客户选片折在“分析复核/修图协作”之间，没有独立标出跨端等待；它只能是视图分组，不能作为状态机。
- 上传与分析：`backend/app/api/v1/photos.py:30-61,64-120,143-171,175-209`；`frontend/src/pages/photographer/UploadPage.tsx:50-111`；`frontend/src/pages/photographer/AnalysisResultPage.tsx:42-64,130-152`。单张 AnalysisResult 的“reviewed”与 Order 的 WAITING_REVIEW 不能混写。
- 发布与提交：`backend/app/api/v1/selections.py:32-104,119-158`；`backend/app/services/customer_workflow.py:113-127,151-168,207-299`；`backend/app/api/v1/customer.py:174-212`；B 只读页 `frontend/src/pages/business/SelectionManagementPage.tsx:7-12`；客户端函数虽存在于 `frontend/src/api/selections.ts:29-39`，但当前挂载页面没有调用发布操作。
- 修图任务与客户确认：`backend/app/api/v1/retouch.py:55-117,159-214,239-262,296-357`；当前 B 页 `frontend/src/pages/photographer/RetouchPage.tsx:27-56,68-85,99-155`。原生能力缺口：`C:/Users/Chase/Desktop/LensFlow-Wechat/miniprogram/services/order-progress.ts:17`；`C:/Users/Chase/Desktop/LensFlow-HarmonyOS/entry/src/main/ets/models/Orders.ets:30`；这两个源码位置明确标记当前无修图确认操作。
- 编辑器回程与成品保存：`frontend/src/pages/photographer/PhotoEditorPage.tsx:30-55`；`frontend/src/components/photo-editor/PhotoWorkbench.tsx:27-47,57-59`；`SaveRenditionButton.tsx:33-70`；成品 API `backend/app/api/v1/photo_renditions.py:30-104,142-180`。
- 成品库与正式交付：`frontend/src/pages/photographer/DeliveryLibraryPage.tsx:29-62,65-99`；`frontend/src/components/delivery-library/DeliveryRenditionPicker.tsx:11-13,34-44,60-71`；`frontend/src/pages/photographer/DeliveryPage.tsx:45-76,110-156`；`backend/app/api/v1/deliveries.py:32-97,148-187`；客户媒体 `backend/app/services/customer_media.py:39,122-170`。

## 5. 设计应解决的断点，及当前后端能否承接

| 优先问题 | 当前断点 | 拟增前端 / IA；后端边界 |
| --- | --- | --- |
| P0 预约确认后找到订单 | 只有缓存刷新，无真实新订单链接；Booking 与 Order 编号易混淆。 | 在确认结果用现有 GET /orders 按 booking_id 查服务端授权结果，展示订单链接；无需假设新增 API；保留重读及冲突状态。 |
| P0 分析到发布选片 | 分析页只改单图标记；无推进复核动作、无挂载发布表单；SelectionManagement 只有只读。 | 暴露既有 ANALYZING→WAITING_REVIEW 转换和现有 SelectionSet 发布表单；发布成功回选片状态。不能用通用状态 PATCH 替代创建集合。 |
| P0 修图至客户确认 | B 没提交客户确认动作，C 两原生端没有确认 UI；当前可用界面不能覆盖完整闭环。 | Web 设计可补 B 显式提交待确认；C 修图结果/反馈/确认仅登记为外部依赖，不纳入本轮 Web 实施或重写客户端。保留后端兼容确认行为、角色与状态机，不让 B 代 C 确认；跨端另行验收。 |
| P1 修图任务与基础编辑脱节 | RetouchTask、RetouchVersion 与照片编辑器/rendition 没自动联动；版本列表还展示 storage_key。 | 先明确“为哪个任务制作什么预览”，入口保留 task/photo/order 上下文；可设计使用既有 blob+version 上传链，不能声称已有自动关联接口。用户信息改为版本、时间、预览等，不把 storage_key 当操作材料。 |
| P1 等待节点不可辨 | 选片与客户修图确认跨端等待，被工具导航隐去。 | 订单阶段明确“下一位操作者”“等待什么”“如何刷新/联系”；工具入口与推进订单的按钮分开。 |
| P1 返回路径不稳定 | BookingDetail/Retouch/Delivery 使用历史返回；Analysis 固定回 Upload；从 Analysis 进基础修图默认回 Upload。 | 业务页固定回父订单/预约列表；工具可保留已校验来源、筛选/比较与待办来源；直接打开仍有可靠回程，避免返回外部页。 |
| P1 管理员可接拍的发现性 | 无可预约目录只显示说明，无 `/company/members` 入口及回预约上下文。 | 以管理身份和“允许新预约”两个维度说明，沿既有独立 bookability PATCH；不更改角色、不自动开启。 |
| P1 保存与交付语义 | 页面同时使用“成品库/交付库”；库内版本有二次确认，本地文件选择即交付。 | 对用户统一“成品库（私有）”与“正式交付”；本地文件也可拟增最终确认。仍使用既有 Delivery 写入接口。 |

## 6. 兼容性与后续设计验收边界

1. **CAS 保留。**公司审核 `expected_status`、预约 pending 条件更新、选片 `expected_revision`、图像草稿/source 指纹、正式交付状态条件更新各自解决不同冲突；不能为了简化页面删除其中任意一种。409 时说明已变化、重新读取权威快照；不要无条件重发并改变用户意图。证据：`companies.py:199-215`、`bookings.py:117-123`、`customer_workflow.py:207-281`、`SaveRenditionButton.tsx:38-50`、`deliveries.py:63-69`。
2. **MediaGrant 保留。**B 私有照片/成品和 C 已发布选片/正式交付分工保持；C 的资源投影不应暴露内部 storage_key；授权 Header 和当前资源归属复查不能改成带 token 的 URL。平台审核权不增加像素权。证据：`backend/app/services/photo_access.py:12-29`、`backend/app/api/v1/customer.py:256-277`、`backend/app/services/customer_media.py:122-170`。
3. **Bookability 保留。**关闭预约不取消已有订单、不撤销管理员；staff/未激活/停用账号不能借开关获得预约资格；B、微信、Harmony 必须继续使用同一公司摄影师目录。证据：`backend/app/services/tenancy.py:93-111`、`backend/app/services/companies.py:313-337`。
4. **历史数据保留。**NULL-company 不推测归属、不自动迁移给新公司、不让管理员认领未分配历史预约；保留原明确摄影师/客户权限例外。证据：`backend/app/services/tenancy.py:34-82`，`frontend/src/components/business/BusinessRoute.tsx:19-32`。
5. **后端可用与前端待建分开验收。**本轮文档只证明源码中存在相应能力和缺口；未来需逐步验证 A 创建/加入各分支，B 确认后的真实 Order 导航，C 真实选片/CAS、修图版本、C 确认、保存不交付、取消不交付、正式确认一次交付等。未完成的页面与移动端确认流程必须仍标待实现；不能用旧测试、夹具、Mock 或已有“预约→企业接收”确认扩写成全摄影业务通过。

本文的页面与交互建议均未实施。是否补入口、重排导航、统一命名及补原生修图确认，由本轮 UX 总体方案汇总；没有在文档生成过程中更改真实公司设置或业务数据。
