# Roadshow UX Architecture Freeze：导航与访问状态图

日期：2026-11-03。结论类型：**源码审计事实 + 待实施导航提案**。本文件不代表界面已改造、浏览器已验收或服务已发布。本轮仅新增文档；没有修改产品代码、执行业务写入测试、连接远端或提交版本。适用目录及其上级未发现 `AGENTS.md`。

审计基线为当前工作树中的 `ROADSHOW_B2B2C_HANDOFF.md`、`ROADSHOW_BOOKABILITY_FIX.md`、`ROADSHOW_API_CONTRACT.md` 以及下列实际源码。交接文件中的既往测试、用户确认、部署记录保留其原有证据级别，本轮不把它们升级为新的验证。尤其是当前 Web 是否可用、真实身份当前权限、手机端行为、桌面/移动端截图，须由本轮独立证据确认。

本轮浏览器证据由主任务统一登记到 `docs/ux/evidence/browser-manifest.json`。受保护页若在完全拦截 API 的浏览器上下文中使用明确合成数据回放，只能记为 `RENDER_VERIFIED_SYNTHETIC_READ_ONLY`；它可证明当前组件渲染与入口表现，不能证明真实登录、真实权限、云端业务或状态写入。公开页与匿名受保护跳转也不能替代九状态真实权限验收。本文件不自行认定 manifest 中尚未登记的检查已通过。

## 1. 先冻结身份与业务边界

1. `User.role=admin` 是平台管理员；`User.role=photographer` 是 B 端账户类别；公司内真正的岗位来自 `membership.role=company_admin | photographer | staff`。导航不能把全局 `photographer` 一律显示为“摄影师”，也不能修改全局角色来解决入口问题。依据：`ROADSHOW_API_CONTRACT.md:7–13`；`backend/app/services/companies.py:114–142` `register`；`backend/app/services/tenancy.py:11–31` `active_membership/company_admin`。
2. “公司可用”需要公司 `approved`、成员 `active`，后端还要求当前账号有效。`is_bookable` 是独立预约资格；管理员可以管理公司并同时接拍，开启/关闭不改变管理员角色、激活状态、批准时间或已有订单。依据：`frontend/src/api/business.ts:49–52` `hasCompanyAccess/hasBusinessWriteAccess`；`backend/app/services/tenancy.py:11–23,93–111`；`backend/app/services/companies.py:313–337` `update_bookability`；`ROADSHOW_BOOKABILITY_FIX.md:7–11`。
3. 企业范围与历史范围必须同时表达：`legacy_access_available` 仅说明账号有明确归属的 `company_id=NULL` 历史订单，不授予任何公司的权限，也不允许认领历史未分配预约。依据：`backend/app/services/companies.py:163–184` `session`；`backend/app/services/tenancy.py:34–54,57–82` `business_scope/authorize_business`；`ROADSHOW_B2B2C_HANDOFF.md:26–28`。
4. Web 是 B 端与独立平台管理入口。客户在微信/HarmonyOS 完成预约、客户选片及客户确认；Web 的 `/orders/:id/selection` 是只读客户选片状态。依据：`frontend/src/App.tsx:33–124` `router`；`frontend/src/components/business/BusinessRoute.tsx:22` `BusinessAccess`；`frontend/src/pages/business/SelectionManagementPage.tsx:7–12`；`ROADSHOW_B2B2C_HANDOFF.md:45–51`。
5. 保存成品与正式交付是两个步骤。跨订单成品入口不能把“保存版本”解释成“已向客户发布”；正式交付仍进入订单的交付确认页。依据：`frontend/src/pages/photographer/OrderDetailPage.tsx:68–78,109–115` `chooseAction/OrderWorkflowNavigation`；`frontend/src/pages/photographer/DeliveryPage.tsx:105–149`；`ROADSHOW_B2B2C_HANDOFF.md:18`。

## 2. 当前路由事实清单

下表记录已挂载路由，而不是磁盘中存在但未挂载的页面。`App.tsx` 将 `BusinessRoute` 别名为 `ProtectedRoute`；该业务门禁内部再调用基础登录门禁。因此不能只看页面文件名或只看全局角色推断权限。依据：`frontend/src/App.tsx:22,33–124`；`frontend/src/components/business/BusinessRoute.tsx:11–33`。

| 当前路由 | 当前页面 / 门禁 | 当前上层导航归属 | 来源定位 |
|---|---|---|---|
| `/` | `LandingPage`，公开 | 公共首页 | `frontend/src/App.tsx:37`；`frontend/src/pages/LandingPage.tsx:7–9,23–31` |
| `/landing` | 重定向 `/` | 公开别名 | `frontend/src/App.tsx:38` |
| `/login`、`/register` | `LoginPage/RegisterPage`，公开；注册必须创建或加入公司 | 公共登录/注册 | `frontend/src/App.tsx:39–40`；`frontend/src/pages/auth/RegisterPage.tsx:17–35,65–70` |
| `/company/status` | `CompanyStatusPage`，`mode=onboarding`；B 账号可进入，平台被送回平台页 | 当前“公司”；实际包含申请、等待、拒绝重提和有效状态 | `frontend/src/App.tsx:41`；`frontend/src/components/business/BusinessRoute.tsx:25–28`；`frontend/src/pages/business/CompanyStatusPage.tsx:18–38` |
| `/company/members` | `CompanyMembersPage`，`mode=members`；有效公司管理员 | 当前“成员” | `frontend/src/App.tsx:42`；`frontend/src/components/business/BusinessRoute.tsx:28–29`；`frontend/src/pages/business/CompanyMembersPage.tsx:22–33` |
| `/platform/companies` | `PlatformCompaniesPage`，`mode=platform`；全局 admin | 当前平台唯一“公司审核” | `frontend/src/App.tsx:43`；`frontend/src/components/business/BusinessRoute.tsx:25–26`；`frontend/src/pages/business/PlatformCompaniesPage.tsx:10–24` |
| `/dashboard` | `DashboardPage`，有效公司或历史例外 | 当前“工作台” | `frontend/src/App.tsx:53–59`；`frontend/src/components/Layout.tsx:46–51`；`frontend/src/pages/photographer/DashboardPage.tsx:22–54` |
| `/bookings`、`/bookings/:id` | `BookingsPage/BookingDetailPage`，有效公司或历史例外；具体记录由 API 限定 | 当前“预约”；详情未获得独立一级入口 | `frontend/src/App.tsx:44–51`；`frontend/src/components/Layout.tsx:48,70–72`；`frontend/src/pages/business/BookingsPage.tsx:11–13` |
| `/orders`、`/orders/:id` | `OrdersPage/OrderDetailPage`，有效公司或历史例外 | 当前“订单”；详情归订单 | `frontend/src/App.tsx:61–75`；`frontend/src/components/Layout.tsx:49,70–72` |
| `/orders/:id/upload` | `UploadPage`，`write` | 订单内操作 | `frontend/src/App.tsx:77–84` |
| `/orders/:id/library`、`/orders/:id/light-table` | `PhotoLibraryPage/LightTablePage`，`write` | 订单内图库、灯箱 | `frontend/src/App.tsx:85–86` |
| `/orders/:id/photos/:photoId/edit` | `PhotoEditorPage`，`write` | 单张照片工作台，依赖订单 | `frontend/src/App.tsx:87–90` |
| `/orders/:id/analysis` | `AnalysisResultPage`，`write` | 订单内分析复核 | `frontend/src/App.tsx:91–98` |
| `/orders/:id/retouch` | `RetouchPage`，`write` | 订单内修图协作 | `frontend/src/App.tsx:99–106` |
| `/orders/:id/selection` | `SelectionManagementPage`，基础业务可读门禁 | 订单内客户选片状态；不是 Web 客户选片提交页 | `frontend/src/App.tsx:107–114`；`frontend/src/pages/business/SelectionManagementPage.tsx:7–12` |
| `/delivery-library`、`/orders/:id/delivery-library` | 同一 `DeliveryLibraryPage`，`write`；前者跨订单，后者订单内 | 当前“交付库”；两种路径均高亮该项 | `frontend/src/App.tsx:35–36`；`frontend/src/components/Layout.tsx:50,70–72` |
| `/orders/:id/delivery` | `DeliveryPage`，基础业务可读门禁，上传/下载等另按 `isPhotographer` 判定 | 订单内正式交付 | `frontend/src/App.tsx:115–121`；`frontend/src/pages/photographer/DeliveryPage.tsx:36,105–149` |
| `/404`、其他路径 | `NotFoundPage` / 重定向 `/404` | 错误恢复页 | `frontend/src/App.tsx:123–124` |

**不存在的已挂载页面：**当前没有 `/company/settings`、有效公司资料编辑页、全局图库页、全局上传页、全局分析页、全局修图页或新的“影像工作流首页”。`/client*`、单数 `/booking` 也不在路由表中。依据：完整 `frontend/src/App.tsx:33–124`；合同 `ROADSHOW_API_CONTRACT.md:52`。以上是当前路由表范围内的否定结论，不等于断言磁盘没有同名草稿文件。

### 2.1 当前导航、登录落点与门禁行为

| 当前行为 | 源码事实 | 导航含义 |
|---|---|---|
| 有效公司管理员主导航 | 工作台、预约、订单、交付库、成员、公司 | 6 项并列，将业务与组织申请混在一层；`frontend/src/components/Layout.tsx:43–54` `navItems` |
| 有效公司摄影师主导航 | 工作台、预约、订单、交付库、公司 | 仍有“公司”，没有成员管理；同上 |
| 有效 staff 主导航 | 工作台、预约、订单、公司 | 不显示交付库和成员；同上及 `frontend/src/api/business.ts:49–52` |
| 无有效公司且无历史例外 | 仅“公司”及主题、退出 | 业务门禁去 `/company/status`；品牌仍指向 `/dashboard`，会再次门禁跳转；`frontend/src/components/Layout.tsx:46–61`，`frontend/src/components/business/BusinessRoute.tsx:28` |
| 有历史例外但无有效公司 | 工作台、预约、订单、交付库、公司 | 这些导航的出现不等于获得公司业务；`Layout.tsx:46–54` 与 `api/business.ts:50–52`，对象限制见 `tenancy.py:34–54` |
| 平台 admin | 仅“公司审核” | 业务/成员/入驻路径被重定向 `/platform/companies`；`Layout.tsx:43`，`BusinessRoute.tsx:25` |
| 登录成功 | admin 直接去平台页，其余 B 账号先去 `/dashboard` | 待审等状态由下一层门禁再送状态页；没有已实现的按成员状态直接落点，也没有恢复原目标逻辑；`frontend/src/pages/auth/LoginPage.tsx:35–42` |
| 注册成功 | 一律 `/company/status` | 默认表单选择加入，创建/加入都会先待审；不接受用户自选全局角色；`RegisterPage.tsx:17,27–35`，`backend/app/services/companies.py:114–142` |
| 状态更新 | 公司状态页有手动刷新；有效状态提供“进入企业工作台”链接 | 审批通过后本页不会自动跳工作台；session 缓存 15 秒、窗口聚焦刷新，不是推送；`CompanyStatusPage.tsx:35–38`，`frontend/src/components/business/useBusinessSession.ts:9–15` |
| 登录失效 | 基础门禁缺 token 去登录，首轮 `/auth/me` 核验；业务请求同 token 的 401 清会话并转登录 | 没有已实现的失效原因页或安全返回目标；`frontend/src/components/ProtectedRoute.tsx:15–38`，`frontend/src/api/client.ts:28–42` |

### 2.2 “企业设置”是否有真实能力

**结论：已有组织申请和成员管理能力；尚无可持续编辑有效公司资料的“企业设置”。**导航提案不得把当前“公司”直接换名为“企业设置”，也不得制作没有 API 支撑的保存按钮。

| 能力 | 当前实际支持 | 证据 |
|---|---|---|
| 入驻时填写名称、介绍、公开电话 | 有，创建表单 | `frontend/src/components/business/CompanyChoiceFields.tsx:24–28`；`backend/app/schemas/company.py:18–22` `CompanyCreate` |
| 公司被拒后创始人修改材料并重提 | 有，仅本人被拒公司；恢复待审，并重置 bookability 为 false | `frontend/src/pages/business/CompanyStatusPage.tsx:18–26,37`；`backend/app/services/companies.py:246–280` `resubmit` |
| 有效公司名称/介绍/联系电话日常编辑 | 本次审计未找到：前端只有 create/resubmit；后端 companies 路由只有相应 POST、公开 GET、审批 PATCH、成员 PATCH | `frontend/src/api/business.ts:24–47`；完整 `backend/app/api/v1/companies.py:34–177`；`frontend/src/App.tsx:33–124` |
| 读取自己公司及审核状态 | 有，通过 business session，公司页显示名称、公司/成员状态、审核说明 | `frontend/src/api/business.ts:21–23`；`CompanyStatusPage.tsx:34` |
| 审核普通成员、设置 photographer/staff、拒绝/停用 | 有，仅有效同公司管理员，不能授予 company_admin，也不能通过员工审核接口修改创始管理员 | `CompanyMembersPage.tsx:22,30–33`；`backend/app/services/companies.py:283–310`；`backend/app/schemas/company.py:106–115` |
| 管理员同时接拍、单独开关可预约 | 有，成员页管理员行单独开关；使用独立严格布尔 PATCH | `CompanyMembersPage.tsx:23,33`；`frontend/src/api/business.ts:46–47`；`backend/app/services/companies.py:313–337`；`backend/app/schemas/company.py:124–128` |
| 平台暂停/恢复公司 | 有，独立平台权限；公司管理员不拥有该能力 | `PlatformCompaniesPage.tsx:21–24`；`backend/app/api/v1/companies.py:125–144`；`backend/app/services/companies.py:187–243` |

**可实施命名：**“公司状态”可以改为“公司概况与状态”，但新呈现的成员角色、可预约状态只能读取现有 session；当前页面尚未显示这两项。若以后需要真正企业资料编辑，应单独定义接口、审核影响与保存反馈，再开放“企业资料设置”。这项扩展不进入本轮实施范围。数据可得性证据：`frontend/src/api/business.ts:9–11`；当前显示范围：`CompanyStatusPage.tsx:34`。

## 3. 最终导航提案：保留任务层级，平台独立

以下均为**提案，尚未实现**。基于上述路由事实，四个候选分组必须先检验能力支撑：

| 候选一级 | 现有能力能否支撑 | 本次冻结建议 |
|---|---|---|
| 工作台 | 有真实 `/dashboard`，已聚合待确认预约与当前订单 | 保留一级；定位为“处理下一项工作”，不再复制完整业务目录。依据：`DashboardPage.tsx:22–54` |
| 业务管理 | 有真实预约、订单、跨订单成品库 | 合并为一级，下设预约、订单、成品库；成品库按写权限显示。依据：`App.tsx:35–36,44–75` |
| 影像工作流 | 上传、图库、灯箱、分析、修图都需要 `/orders/:id`；没有真实全局工作流首页 | **不新增独立一级**；固定为订单内二级流程。跨订单成品库留在业务管理二级，避免为四栏增加空首页。依据：`App.tsx:77–121`，`OrderDetailPage.tsx:109–115` |
| 组织管理 | 有公司状态与成员页，没有通用企业设置 | 一级下仅“公司概况与状态”“成员与摄影师”；后者限公司管理员。依据：`App.tsx:41–42`；`CompanyStatusPage.tsx:34–38`；`CompanyMembersPage.tsx:25–33` |

**建议冻结为 3 个企业一级：工作台 / 业务管理 / 组织管理。**“影像工作流”作为有订单上下文的流程带。四分组是假设，本次方案按真实能力收敛；如果后续有跨订单影像任务队列的用户证据，再单独评估第四个一级，不能先发明页面与统计指标。

### 3.1 一级、二级与目标路由

| 工作区 | 一级 | 二级 | 复用目标 | 谁可见 | 进入/返回规则（提案） |
|---|---|---|---|---|---|
| 企业 | 工作台 | 无强制下拉层 | `/dashboard` | 有效公司管理员/摄影师/staff | 角色化首屏；主要动作只处理一个当前任务；返回工作台始终到该路径 |
| 企业 | 业务管理 | 预约 | `/bookings` | 有效公司成员 | 详情 `/bookings/:id`；固定返回预约列表并保留筛选；确认成功给订单链接 |
| 企业 | 业务管理 | 订单 | `/orders` | 有效公司成员 | 详情 `/orders/:id`；固定返回订单列表并保留阶段筛选 |
| 企业 | 业务管理 | 成品库 | `/delivery-library` | 有效 company_admin/photographer；历史例外只在历史上下文 | 文案统一为“成品库”；订单筛选进入 `/orders/:id/delivery-library`，返回对应订单或保留的全局筛选 |
| 企业 | 组织管理 | 公司概况与状态 | `/company/status` | 有效公司成员；入驻/失效时转独立状态壳 | 展示当前公司、岗位、状态及本人可预约状态；保持只读；有明确“返回工作台” |
| 企业 | 组织管理 | 成员与摄影师 | `/company/members` | 仅有效 company_admin | 分开呈现成员权限与可预约资格；自身管理员行不显示角色降级控件；返回工作台或公司概况 |
| 入驻 | 不呈现企业一级导航 | 当前申请状态 / 重新申请 | `/company/status` | 无有效公司成员且认证有效 | 顶部仅品牌、当前账号、退出；历史例外另设“本人历史订单”明确入口 |
| 平台 | 平台管理 | 公司审核 | `/platform/companies` | 仅全局 admin | 默认待审筛选；通过/拒绝/暂停/恢复留在同一筛选视图；不出现企业工作台切换 |
| 公共 | 公共首页 | 企业登录 / 企业成员注册 | `/`、`/login`、`/register` | 访客 | 登录与注册均有稳定首页返回；客户继续使用既有原生客户端说明 |

现有目标路由与权限依据：`App.tsx:33–124`；`BusinessRoute.tsx:22–32`；`Layout.tsx:43–54`；对象范围依据 `tenancy.py:34–82`。上表中的新分组、新命名、固定返回和状态壳都是待实施项；不把它们写成当前事实。

**唯一确认位置：**预约分配与确认只在`/bookings/:id`详情；工作台与预约列表只显示状态和进入详情的入口。复用原BookingConfirmation，不在三个页面同时挂载写表单。

### 3.2 订单内二级流程（提案）

```text
业务管理 / 订单 / 订单 #id
  ├─ 订单概况、拍摄安排与操作记录                /orders/:id
  ├─ 照片与上传 → 图库 / 灯箱 / 单张编辑         /orders/:id/{upload,library,light-table}
  │                                             /orders/:id/photos/:photoId/edit
  ├─ 分析复核                                   /orders/:id/analysis
  ├─ 客户选片状态（只读）                        /orders/:id/selection
  ├─ 修图协作                                   /orders/:id/retouch
  ├─ 成品库（保存的版本）                        /orders/:id/delivery-library
  └─ 正式交付（明确确认）                        /orders/:id/delivery
```

该树表达订单内工具归属与可达路径，不是状态机顺序；成品库不是必经阶段。正式阶段带按低保真文件“订单工作区：阶段与工具分开”呈现。也不能把所有工具同时作为按钮堆在首屏。当前已有五步流程带，上传/图库与分析/修图/成品/正式交付均有订单上下文；应复用并按订单阶段呈现主要动作。staff 的流程只提供真实可读页/预览，不出现带编辑含义的入口；禁止路由不借“查看”文案伪装成可读。依据：`OrderDetailPage.tsx:68–93,109–115`；`App.tsx:77–121`；`BusinessRoute.tsx:32`。

全局一级/二级高亮归属保持稳定：预约详情归“业务管理 / 预约”；订单及其全部子页归“业务管理 / 订单”，订单内流程再标当前步骤；跨订单成品库归“业务管理 / 成品库”。当前订单成品库会高亮全局“交付库”，预约详情没有明确前缀高亮，应在实施时修正；证据 `Layout.tsx:70–72`。

## 4. 九状态完整访问矩阵

状态由服务器当前账号、company、membership 共同判断。以下九行是 UX 状态，不是新增数据库角色。`S9` 合并异常入口，但必须细分公司被拒、成员被拒/停用、公司暂停与登录失效的说明和恢复路径。拥有历史订单是横向例外，不能变成第十个企业角色。

### 4.1 当前登录与访问事实

| 状态 | 当前登录落点 / 可见导航 | 当前真实业务范围与限制 | 当前状态变化与返回路径 | 证据 |
|---|---|---|---|---|
| S1 访客 | 公开 `/`；直接访问受保护页去 `/login` | 公开首页、登录、注册；不能取公司业务 | 注册成功去 `/company/status`；登录成功按全局角色去平台或 dashboard；不保留受保护原目标 | `ProtectedRoute.tsx:31–38`；`LoginPage.tsx:35–42`；`RegisterPage.tsx:27–35` |
| S2 已登录 B，未申请 | 登录先 `/dashboard`；无历史则转 `/company/status`；主导航仅“公司” | 创建/加入公司；无租户业务。若有明确历史订单，当前会出现工作台/预约/订单/交付库 | 提交后仍在状态页并刷新；品牌去 dashboard 后会再门禁；历史入口去 `/orders` | `BusinessRoute.tsx:28`；`Layout.tsx:46–61`；`CompanyStatusPage.tsx:19–38` |
| S3 创建公司待平台审核 | 注册直达状态页；再次登录先 dashboard 后转状态页（无历史时） | 状态、审核说明、刷新；不能重复提交有效/待审申请；有历史例外不授租户权 | 审批后刷新出现进入工作台链接；被拒后可重提；无自动进入 workspace | `CompanyStatusPage.tsx:18–38`；`companies.py:38–49,193–230` |
| S4 加入公司待管理员审核 | 同 S3，但说明为联系公司管理员 | 默认 pending/staff/unbookable；不能看公司客户资料 | 管理员批准后刷新再进入工作台；拒绝可重新申请；无历史时只有公司导航 | `CompanyChoiceFields.tsx:21–22`；`CompanyStatusPage.tsx:34–38`；`companies.py:81–103,283–310` |
| S5 有效 company_admin | 登录 `/dashboard`；6 项扁平导航 | 本公司全部预约/订单及授权影像写入；成员审核、摄影师分配；可独立开启自己接拍；无平台审批 | 手动进公司状态；暂停后刷新 session 才改变前端门禁，后端即时按当前状态拒绝租户访问；明确历史订单保留 | `Layout.tsx:43–54`；`tenancy.py:11–31,34–82`；`CompanyMembersPage.tsx:33` |
| S6 有效 photographer | 登录 `/dashboard`；工作台/预约/订单/交付库/公司 | 本公司本人订单；本人/未分配 pending 预约；确认只能分配自己且必须当前可预约；无成员/平台管理 | 管理员可改为 staff 或停用；目录资格单独可开关；页面会话依赖刷新，后端当前状态持续裁定 | `Layout.tsx:46–54`；`tenancy.py:47–53,93–111`；`BookingConfirmation.tsx:13–27`；`ROADSHOW_API_CONTRACT.md:42` |
| S7 有效 staff | 登录 `/dashboard`；工作台/预约/订单/公司 | 同公司订单与预览只读；无租户写入、成品导出、成员管理。本人明确历史订单例外仍按历史归属判定 | 卡片可能给出上传/修图链接，点击后只读拦截；角色变化由管理员处理 | `Layout.tsx:46–54`；`tenancy.py:44–45,69–75`；`OrderWorkItem.tsx:37`；`orderWorkflow.ts:21–27`；`BusinessRoute.tsx:32` |
| S8 platform_admin | 登录 `/platform/companies`；仅公司审核 | 公司入驻/拒绝/暂停/恢复。Web 不呈现企业页；平台原有订单元数据权不自动获得私有媒体权 | 过滤默认 pending；操作刷新平台列表；其他业务路径回平台页；退出去 login | `LoginPage.tsx:41`；`BusinessRoute.tsx:25`；`PlatformCompaniesPage.tsx:10–24`；`backend/app/services/photo_access.py:12–19` |
| S9 拒绝 / 停用 / 暂停 / 登录失效 | 认证有效：通常先 dashboard，再无租户权时去状态页；有历史例外仍可进历史业务。失效/账号停用：401 去 login | 被拒/disabled 成员可重申；被拒创始人可重提；暂停公司不可通过重复申请绕过；无租户写入。token 失效时任何企业入口不开放 | 状态页手动刷新/重提；公司恢复或成员重新批准后再进 workspace。401 清当前会话，现无保留原目标的返回实现 | `CompanyStatusPage.tsx:18–38`；`companies.py:38–49,81–103,246–280`；`backend/app/deps.py:18–40`；`api/client.ts:28–42` |

上表简写路径均指本文件第 2 节已列完整路径；同名 `companies.py` 若未注明目录，指 `backend/app/services/companies.py`；同名 `BusinessRoute.tsx` 指 `frontend/src/components/business/BusinessRoute.tsx`。表中“当前真实业务”以后端对象授权为准，不等于该角色每个操作均已在本轮浏览器点击验证。

### 4.2 待实施的登录落点、唯一主要任务、导航与恢复矩阵

| UX 状态 | 登录后的确定落点（提案） | 唯一主要任务 | 可见导航 / 可用业务 | 隐藏项与禁止动作 | 状态改变后的去向 | 确定返回路径 |
|---|---|---|---|---|---|---|
| S1 访客 | `/`；受保护目标先 `/login` | **登录企业账号**；无账号时注册为次动作 | 公共首页、登录、注册；公开公司选择只用于申请 | 全部企业与平台导航、Web 客户业务 | 注册 create → S3；注册 join → S4；登录后先核验 session 再分流 | 登录/注册 → `/`；互相切换不清除无敏感表单信息；成功后只恢复仍有权限的内部目标 |
| S2 已登录 B，未申请 | `/company/status` 的未关联状态 | **提交公司关联申请** | 状态壳；加入/创建作为同一申请任务的两种选择；本人历史订单是独立次入口 | 工作台、公司业务、成员管理、平台；不得因历史例外出现完整公司导航 | 创建 → S3；加入 → S4；失败留在表单并保留输入 | 公开首页和退出；历史列表有明确“返回公司申请” |
| S3 创建公司待审 | `/company/status` 的平台待审状态 | **查看公司审核进展**（刷新为主动作） | 申请摘要、审核方“平台”、当前成员未生效、刷新；历史次入口按条件出现 | 重复申请、公司业务、成员管理、预约开关、平台入口 | approved + active → 显示“进入企业工作台”，点击到 S5；rejected → S9 重提状态 | 刷新留当前状态；退出→登录；历史订单→返回申请状态 |
| S4 加入公司待审 | `/company/status` 的成员待审状态 | **查看成员审核进展** | 公司名、审核方“公司管理员”、申请岗位待审核、刷新；历史次入口按条件出现 | 公司客户与业务、成员审核、可预约开关、创建第二个有效申请 | active/staff → S7；active/photographer → S6；rejected → S9；绝不自动成为管理员 | 刷新留当前状态；退出→登录；历史订单→返回申请状态 |
| S5 有效 company_admin | `/dashboard` | **处理本公司下一项待办**（优先待确认预约，再当前订单） | 工作台；业务管理→预约/订单/成品库；组织管理→公司概况/成员与摄影师；全部本公司授权业务；本人接拍资格独立显示 | 平台审批、跨公司数据、客户代选、创始管理员降权；隐藏不存在的企业设置 | bookability 改变留成员页并显示保存反馈；公司 suspended → S9 状态壳；当前任务完成回本公司待办 | 预约详情→预约；订单子页→同订单；成员/概况→工作台；保留筛选与滚动位置 |
| S6 有效 photographer | `/dashboard` | **继续本人当前订单** | 工作台；业务管理→预约/订单/成品库（本人范围）；组织管理→公司概况；同公司未分配 pending 预约可接受本人 | 成员管理、平台、其他摄影师订单、代他人接单、自己修改可预约资格、客户代选 | 改 staff → S7 并收回写入口；停用/公司暂停 → S9；bookability=false 后既有订单仍可继续，只收回新预约选择 | 订单子页→本人订单详情→订单列表；无本人订单时次入口引导查看可接受预约 |
| S7 有效 staff | `/dashboard` 的只读视图 | **查阅公司订单进度** | 工作台；业务管理→预约/订单；组织管理→公司概况；公司订单、客户选片状态、允许的预览与交付记录 | 上传、分析复核、图库编辑、修图、成品库、导出/交付发布、确认预约、成员/平台；卡片主要链接只能到可读订单详情 | 被批准为 photographer → S6；停用/暂停 → S9；本人历史例外按明确历史上下文恢复原权利 | 所有业务详情→相应列表；无权深链→解释 + 返回订单，不出现反复进入被禁页的按钮 |
| S8 platform_admin | `/platform/companies` | **处理待审核公司申请** | 独立平台壳；平台管理→公司审核；公司状态筛选、审核说明及对应合法操作 | 企业工作台/组织成员/拍摄工作流、任何因平台权限扩展的私有媒体入口；不设平台/公司身份切换按钮 | 通过/拒绝/暂停/恢复留筛选页并刷新；冲突时保留说明并读回当前状态；登录失效→login | 公司审核操作→原筛选与列表位置；退出→平台登录；不返回企业 dashboard |
| S9 拒绝 / 停用 / 暂停 / 登录失效 | 会话有效→`/company/status` 的对应原因视图；失效/账号停用→`/login` 并解释需重新登录 | **完成当前可执行的恢复步骤**（由子状态唯一确定，见下表） | 只显示自身状态与恢复动作；历史订单仅认证有效且明确归属时作为次入口 | 全部租户业务/组织写入；暂停状态不展示“重新申请绕过暂停”；失效会话不显示缓存公司数据 | 重提→S3；重新申请加入→S4；平台恢复公司且原成员有效→原 S5/S6/S7；重新登录后重新核验全部状态 | 错误深链→自身状态；状态详情→状态壳；登录成功只恢复核验允许的目标，否则走当前状态落点 |

**提案依据与实施边界：**S1–S4 复用 `LoginPage.tsx:35–42`、`RegisterPage.tsx:27–35`、`CompanyStatusPage.tsx:18–38` 的能力；S5–S7 复用 `tenancy.py:11–82` 的范围及 `BookingConfirmation.tsx:13–27` 的接单规则；S8 复用 `PlatformCompaniesPage.tsx:10–24`、`photo_access.py:12–19`；S9 复用 `companies.py:38–49,81–103,187–280` 与 `deps.py:18–40`。新的 session 分流、导航壳、返回目标、卡片裁剪、失效说明均待后续授权实施。

### 4.3 S9 必须细分的恢复动作

| 子状态 | 状态文案应说明什么 | 唯一主要动作（提案） | 不能承诺的恢复 |
|---|---|---|---|
| 创始公司被拒 | 公司名、拒绝原因；只有原创始人可重提本人被拒公司 | 修改申请材料并重新提交 | 不得显示“直接进入工作台”；重提仍 pending，bookability 默认 false |
| 加入申请被拒 | 成员未获准，不获得公司数据 | 重新申请加入已审核公司 | 不继承前一次摄影师/管理员资格 |
| 成员 disabled | 成员资格已停用，历史订单例外单列 | 重新申请加入 | 管理员不能在成员页一键恢复 disabled；必须 pending 后重新审核 |
| 公司 suspended | 公司暂停与成员个人状态分别显示；等待平台处理 | 刷新公司状态 | 不提供重复创建/加入以绕过已有 active/pending 约束，也不能承诺恢复时间 |
| token 过期/撤销、账号全局停用 | 当前身份无法继续核验；不显示旧公司缓存 | 重新登录；若账号仍停用则展示认证返回的原因 | 不自动恢复权限、不自动重放提交/交付/成员修改 |

依据：`CompanyStatusPage.tsx:18–38`；`companies.py:38–49,81–103,246–280,295–304`；`backend/app/deps.py:18–40`；`frontend/src/api/client.ts:31–42`。公司恢复仅 `suspended→approved`，拒绝公司要创始人重提；不能用同一个“恢复”按钮混淆。依据：`companies.py:193–201,246–280`。

### 4.4 历史订单例外如何穿过九状态

- S2/S3/S4/S9 在账号仍有效且 `legacy_access_available=true` 时，状态壳显示“本人历史订单”次入口。进入后显式标识“历史订单 / 尚未归入公司”，保留原明确归属权限；返回始终回当前申请/恢复状态。不能据此开放该公司预约、成员或跨公司媒体。事实依据：`companies.py:175–183`；`tenancy.py:41–54,64–66`；当前状态页已有历史提示 `CompanyStatusPage.tsx:36`。
- S5/S6/S7 的公司数据与历史数据可以在同一业务列表内分组显示，但权限逐订单计算。即使当前 membership=staff，本人 NULL-company 历史订单仍保留其原始摄影师权利；这不应被写成“staff 全部只读”。事实依据：`tenancy.py:42–45,64–66`；`frontend/src/api/business.ts:50–52`。提案应在历史上下文展示相应编辑能力，不把它推广到同公司订单。
- 旧账号申请/加入公司不会自动将历史订单并入公司；不显示认领/迁入按钮，也不以导航重构引入数据归属修改。依据：`ROADSHOW_B2B2C_HANDOFF.md:26–30`；`CompanyStatusPage.tsx:36`。

## 5. 实施前必须处理的源码冲突

| 优先级 | 当前可复现于源码的冲突 | 方案约束 / 验收目标 | 证据 |
|---|---|---|---|
| 高 | 只读 staff 的工作台/订单卡仍按订单阶段给“上传照片”“复核照片”“继续修图”等链接，点击后才被 `write` 门禁拦截 | 卡片按具体订单授权选主动作；staff 公司订单只到可读详情；不能把错误拦截当完成任务 | `frontend/src/components/workspace/OrderWorkItem.tsx:34–38`；`frontend/src/utils/orderWorkflow.ts:21–27`；`frontend/src/components/business/BusinessRoute.tsx:32` |
| 高 | `RecentRenditionSummary` 仅根据全局 photographer 开启并提供成品链接，没有 membership 写权限判断 | staff 公司视图与待审状态不出现写权限成品入口；历史例外在明确历史上下文保留 | `frontend/src/components/workspace/RecentRenditionSummary.tsx:9–18`；`frontend/src/pages/photographer/DashboardPage.tsx:51` |
| 高 | 有历史例外且无有效公司时 `hasBusinessWriteAccess(session)` 已为 true，`needsLegacyCheck = write && !hasBusinessWriteAccess(...) && legacy...` 因而不启动；不能声称前端每次都核对了历史订单 | 后续实现需按目标订单归属约束界面与写路由；本轮不改后端授权、不改变历史权利。当前安全结论只来源于后端对象校验 | `frontend/src/api/business.ts:49–52`；`frontend/src/components/business/BusinessRoute.tsx:19–21,30–32`；`backend/app/services/tenancy.py:34–82` |
| 中 | 所有非平台登录一律先 dashboard；未申请、创建待审、加入待审与异常状态由二次重定向处理 | 登录后核验 business session 一次，按矩阵落点；审批通过仍尊重当前状态页阅读，不强制瞬跳 | `LoginPage.tsx:35–42`；`BusinessRoute.tsx:25–29`；`CompanyStatusPage.tsx:35–38` |
| 中 | “公司”同一页承担申请、审核状态、有效公司概况；没有真正有效公司设置接口 | 状态壳与有效组织导航分开表达；不给“企业设置”虚假可编辑承诺 | `Layout.tsx:53`；`CompanyStatusPage.tsx:18–38`；`api/business.ts:24–47`；`backend/app/api/v1/companies.py:34–177` |
| 中 | 全局“交付库”、订单流程“成品库”对应相同组件；订单成品库会离开订单一级高亮；预约详情未按前缀高亮 | 统一“成品库”，在订单内保留订单归属；预约详情归预约；正式交付保持独立 | `Layout.tsx:50,70–72`；`OrderDetailPage.tsx:114–115`；`App.tsx:35–36` |
| 中 | 预约详情、交付页只依赖 `navigate(-1)`；直接深链没有稳定的业务返回目标 | 增加与当前记录关联的固定返回；允许返回用户来处仅作次选；保留原列表筛选 | `frontend/src/pages/BookingDetailPage.tsx:73–76`；`frontend/src/pages/photographer/DeliveryPage.tsx:74–76`；订单详情已有固定列表返回 `OrderDetailPage.tsx:81–83` |
| 中 | session 有 15 秒缓存且只聚焦刷新；失效前端菜单可能暂时可见 | 把后端当前状态作为权限结论；操作收到失权响应后清相应业务展示并重新核验，不能承诺前端即时推送 | `useBusinessSession.ts:9–15`；`backend/app/services/tenancy.py:11–23`；`backend/app/deps.py:33–40` |

以上为静态源码证据，不代表本轮已用真实角色在浏览器触发。前端入口不准确也不自动等于后端越权；后续须分别验证“是否出现入口”“能否到达页面”“API 是否允许当前对象操作”。

## 6. 后续页面设计与验证的交付约束

1. 以九状态矩阵分别设计落点，优先完成“未申请 / 两种待审 / 有效管理员 / 只读 staff / 异常恢复”，不能仅设计有效摄影师成功页。路由必须继续双层核验，平台独立；权限校验失败保留错误与重试，不回退展示缓存企业数据。现状基础：`ProtectedRoute.tsx:15–38`；`BusinessRoute.tsx:22–32`。
2. 管理员的“管理岗位”和“允许客户预约”必须分开：显示自身 `company_admin`，仅通过 bookability 保存资格；无可预约成员时，预约确认处提供到成员页的真实入口。不得建议改为 photographer 来接拍。基础：`CompanyMembersPage.tsx:23,33`；`BookingConfirmation.tsx:24–27`；`companies.py:295–296,313–337`。
3. 每个允许访问的详情/操作页都有稳定返回父级；订单子操作始终保留订单 ID 与归属，跨订单库进入订单也应可返回筛选来源。现状对照：`SelectionManagementPage.tsx:11` 已有固定返回订单；`OrderDetailPage.tsx:83` 已有固定返回列表；其余改动属于提案。
4. 后续浏览器证据分别记录九状态、桌面/移动宽度、浅色/深色、主要任务到达与返回、staff 不出现写入口、管理员开启/关闭接拍时角色保持不变、异常状态恢复与无权限深链。截图说明须区分本地合成身份、只读页面核对、用户真实确认与远端真实业务；本文件不宣称上述证据已完成。既往证据边界参考：`ROADSHOW_BOOKABILITY_FIX.md:43–58`；`ROADSHOW_B2B2C_HANDOFF.md:94–100`。

