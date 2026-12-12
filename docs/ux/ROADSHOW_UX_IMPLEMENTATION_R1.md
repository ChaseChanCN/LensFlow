# LensFlow Roadshow UX Implementation R1

日期：2026-11-03。范围：冻结方案的 **P0-01～P0-04，本地主项目 Web 试点**。

已完成“角色落点 → 工作台 → 预约详情 → 分配/确认 → 服务端真实订单 → 返回业务列表”的本地实现与验收。没有新增路由、数据库表或后端接口；没有实施 P0-05～P0-08，没有提交、推送、部署或访问服务器写入。

## 1. 验收结论与证据层级

| 标记 | 结论与边界 |
|---|---|
| `IMPLEMENTED_LOCAL` | P0-01 能力、P0-02 导航返回、P0-03 预约闭环、P0-04 工作台均已落到现有前端 |
| `TEST_VERIFIED` | 最终相关 Vitest：17 文件、250 passed；TypeScript/生产构建通过；35 项现有后端隔离租户测试通过 |
| `BROWSER_VERIFIED` | A～F 的隔离真实 API 路径完成；独立真实 API 响应式截图、合成角色/异常截图、原生键盘补验分别留证。不是公网用户验收 |
| `REMOTE_NOT_DEPLOYED` | 本轮没有 SSH、镜像、迁移、服务器配置或公网静态网站发布 |
| `NOT_VERIFIED` | 本轮真实服务器/真实客户路径、真实短信及微信/HarmonyOS、正式选片到交付全链、盲测和长期性能均未验收 |

证据分四层，不能相互替代：

1. **组件/逻辑测试**：权限、任务分类、缓存撤权、确认锁、查单、安全回程、来源恢复等。
2. **合成角色浏览器**：23 张当前组件截图；131 次 API GET 全部本地回放，0 转发、0 写请求；另有 1440/390 原生键盘测试。
3. **隔离真实 API 浏览器**：真实 FastAPI、SQLAlchemy、可弃用 SQLite、JWT、审批、bookability、预约确认和订单读回；SMS 传输仅 Mock。
4. **公网真实身份**：本轮未执行，不能将前面三层称为线上通过。

## 2. 实际导航与路由

```text
企业工作区
├─ 工作台                 /dashboard
├─ 业务管理
│  ├─ 预约管理            /bookings
│  ├─ 订单管理            /orders
│  └─ 成品库              /delivery-library   私有版本，staff不显示
└─ 组织管理
   ├─ 成员与摄影师        /company/members    仅company_admin
   └─ 公司概况与状态      /company/status     有效成员为只读概况

平台管理工作区
└─ 公司审核               /platform/companies
```

复用 `Layout`、`MaterialScope`、`ThemeToggle` 和现有基础组件。分组使用原生 `details/summary`，不增加空的分组首页或新组件库。预约详情高亮预约，所有 `/orders/:id/...` 工具归订单域；订单级成品库仍归当前订单，全局成品库有独立入口。

平台管理员没有企业经营导航。未入驻、待审、拒绝、暂停、停用用户进入状态页；有本人历史数据时仅保留明确历史入口。Web client 不进入企业工作区，原生 C 端及后端 API 保持不变。

## 3. 不同角色首页

| 身份 | 实际内容 | 不出现的入口 |
|---|---|---|
| company_admin | 紧凑公司/身份、真实成员待审及无人可分配提醒、待确认预约、主动推进订单、等待与安排 | 平台审核、客户自行预约/领片、首页确认表单 |
| photographer | 本人订单、可接受的本人或未分配预约、主动任务与等待分组 | 成员审核、接拍资格管理、平台审批 |
| staff | 公司只读预约动态与订单进度，进入只读详情 | 确认、上传、修图、导出、正式发布等写入口 |
| platform_admin | 独立公司审核页 | 公司营业数据与摄影工作台 |
| 未申请/待审/失效 | 公司状态、负责审核方、刷新状态、已有允许的申请操作 | 空经营 Dashboard |
| 无有效公司但有历史对象 | 状态页与本人历史订单；对象逐一核验 | 泛化企业写权限、全局成品库写入口 |

首页保留真实预约、订单、成员与摄影师目录请求，不发明收益、客户数或 SLA。

- 预约最多展示 3 行；主动/等待订单各最多 4 行，更多进入真实列表。
- 每行仅一个主要链接。确认只能在预约详情发生。
- 订单按已存在状态分类：待交付、待上传/复核、修图任务等为主动任务；分析、客户选片/确认及拍摄安排放入等待/安排。终态不成为待办。同阶段可按最近更新排序，不称作业务紧急度。
- 对重复记录按 ID 保留较新记录；管理员/摄影师/staff 分别按授权业务范围筛选。
- 移出最近成品、最近结束订单、全功能快捷入口和重复统计块。原列表、成品库、影像工具继续存在。
- 请求失败显示错误与重试，不将失败显示成“0项”；403 撤下旧内容并重新核验公司会话。
- 管理员成员提醒明确为“已加载成员”，达到现有 500 条上限时提示不代表全量总数。

## 4. 预约确认的唯一位置

`BookingConfirmation` 只由 `/bookings/:id` 挂载，Dashboard 和预约列表均只有摘要/详情链接。管理员必须显式选择当前目录中的可预约摄影师；摄影师只能接受自己被授权的预约；staff 没有确认入口。

确认过程：

```text
PATCH /api/v1/bookings/{bookingId}/confirm
    ↓ 本次操作加锁，不自动重试
GET /api/v1/bookings/{bookingId}
    ↓ 核对 ID、客户和公司；必须为confirmed
GET /api/v1/orders
    ↓ 按 booking_id 匹配并复核客户/公司/摄影师
唯一合法 Order → 显示“进入订单 #真实ID”
零条/多条/归属不一致/读取失败 → 仅“重新读取订单”
```

不推测 Booking ID 就是 Order ID。实际隔离浏览器确认了 **Booking #3 → Order #1**。确认或网络结果不明、409 后只读核实；不会自动再次提交确认。422 且服务端明确仍 pending 时刷新人员目录、清除失效人选，用户必须重新显式选择，才允许新的一次确认。

无人可分配时，管理员可从同一预约进入成员页，修改 `is_bookable`，再返回原预约并刷新目录。隔离真实 API 验证了管理员本人开启资格后角色仍为 `company_admin`，没有降为 photographer，也没有自动开启开关。

预约编辑中若状态变为已确认、人员改分配、成员降为 staff 或读取失败，撤下旧表单，提交侧再次检查资格；失权后恢复只读摘要。确认组件的局部状态按用户/token/预约/公司及成员状态隔离，旧异步结果不能接管新身份页面。

## 5. 权限与历史对象修复

`hasCompanyAccess` 验证当前用户、已审核公司、激活成员、关联 user/company ID 和已知成员角色；`hasBusinessWriteAccess` 不再把 `legacy_access_available=true` 当作全局写权限。

`hasOrderWriteAccess` / `hasBookingWriteAccess` 使用授权 API 返回的具体对象：

- 公司管理员按本公司对象；摄影师按本人订单及可接受预约；staff 不显示公司写入口。
- 只有明确 `company_id === null` 且 `photographer_id === currentUser.id` 的历史对象保留原有对象级权利；缺失字段、其他归属均关闭入口。
- `BusinessRoute` 的写工具在挂载子页面前读取当前真实 Order。查询失败、ID 不符、对象不属于该用户时不挂载上传/编辑等子页面。
- 同一 token 的公司、成员角色或激活状态变化时，取消并重置旧私有业务查询，保留无关公共公司目录；账号身份不匹配的会话响应拒绝使用。

这些都是前端可见性和上下文修复。后端 tenancy、JWT、MediaGrant、CAS 和真实对象权限继续是最终授权依据，没有被修改或绕过。

## 6. 返回与来源恢复

新增轻量域内 `businessNavigation`，没有新增路由：

- `returnTo` 只允许现有站内业务路径，拒绝外部 URL、坏 ID、重复/未知参数、敏感 token 参数、非规范路径和过深嵌套。
- 预约列表的 `status`、订单列表的 `stage` 保留到详情返回；订单列表还恢复已加载条数及滚动位置。
- 成员页返回同一预约，预约再返回原工作台/原筛选列表。
- 订单工具使用当前 Order 的稳定回程；显式返回地址若指向其他订单，退回当前订单。直接粘贴深链也有合法默认落点。
- 图库/灯箱既有严格筛选、比较参数保持原格式；订单编辑器 `from=order` 恢复订单来源，`from=library` 的比较/筛选和切图、草稿离开保护保留。
- 登录会话恢复后使用合法站内来源；平台管理员仍固定进入平台审核。

可选会话存储只记录导航位置，不存授权或照片内容，30 分钟过期。它不授予任何权限，存储不可用时仍有稳定默认返回。

## 7. 实际测试

| 检查 | 实际结果 |
|---|---|
| 本轮相关 Vitest | **17 文件，250 passed，0 failed**；最终 49.66 秒，2026-11-03 22:37:16 开始 |
| TypeScript | `npx tsc -b --pretty false` 单独检查退出0；最后 `npm run build` 再次包含 `tsc -b` 并通过 |
| Frontend Build | `npm run build`，退出0；Vite 生产构建通过 |
| 项目 Lint | `npm run lint` 实际执行 **oxlint**，退出0；4条既有警告，R1改动文件无警告 |
| ESLint | 当前项目没有 ESLint 命令/依赖，未安装或伪称 ESLint 通过；使用现有 Lint 约定 |
| 后端隔离权限 | `python -m pytest tests/test_company_tenancy.py -q`：**35 passed，1既有依赖警告，48.56秒** |
| 合成角色截图 | 23/23；1440/390 × 深浅；0横溢、0未捕获异常；131 GET全本地回放，0转发/写请求 |
| 原生键盘 | 1440及390：Enter展开、Tab进入链接、Escape关闭并回summary；可信浏览器事件，无JS伪造展开状态 |
| 隔离真实API浏览器 | A～F共9个路径检查完成；另补1440/390×深浅4张真实API页面截图，均无横溢 |

最终前端命令和逐组文件列在 [frontend-vitest.log](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/frontend-vitest.log)；[构建日志](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/frontend-build.log)、[Lint日志](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/frontend-lint.log) 保留原始输出。

4条既有前端警告：`DarkroomVideoBackground.tsx` 两条 effect setState、`ParticlePortrait.tsx` 一条 effect 依赖、`AssetGrid.tsx` 一条库兼容性提示。本轮未动这些文件。后端警告为 Starlette TestClient 的 httpx 弃用提示。

初次尝试 `backend/venv/Scripts/python.exe` 发现缺少 pyvenv.cfg，未运行测试；改用本机已具备现有依赖的 Python 3.12 执行以上隔离测试，没有安装/升级依赖。

## 8. A～F实际路径及原始失败记录

| 场景 | 隔离真实 API/浏览器实际观察 | 其他证据 |
|---|---|---|
| A 管理员 | 工作台 → 预约详情 → 显式选人 → 确认 → Book3关联Order1 → 进入Order1 → 返回订单列表 | 确认锁、409/422/未知结果恢复由组件测试覆盖 |
| B 管理员接拍 | 无人可分配 → 成员页 → 开启本人资格 → 同一预约 → 刷新目录；角色仍company_admin | 成员/目录 API 回读 |
| C 摄影师 | 自己已分配任务 → 自己订单 → 合法当前操作；无公司/平台审核导航 | 其他摄影师写入口测试 |
| D staff | 只读工作动态/详情，无上传/修图/正式发布按钮；直达上传工具拒绝；真实状态写请求403 | 后端35项包含staff和跨租户权限 |
| E 待审/平台 | 真实待审核公司及员工进入状态页；平台账号仅审核公司 | 浏览器真实平台审批只作用于合成公司 |
| F 历史 | 独立库内专门种入NULL-company本人历史对象；停用公司资格后仅此对象允许原操作，当前公司对象和全局写入口拒绝 | 跨公司订单/媒体/导出隔离由现有后端回归覆盖 |

真实浏览器验收使用 `backend/scripts/roadshow_demo.py` 的临时数据库与上传目录。控制文件和测试凭据不作为交付物；验收结束已停止自有服务、销毁临时数据库/上传目录并删除控制文件，见 [isolation.json](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/isolation.json)。真实供应商调用为0。没有使用现有客户数据执行写入。

**没有把失败的整段验收脚本改写成成功。** 早期运行存在选择器文字与ARIA区域名混淆，随后修正；第04轮已完成全部9个业务路径检查，末尾CDP等待返回DOM对象而非布尔值导致脚本停止。响应式补充运行完成4张截图后，最初键盘输入缺少回车字符，仍停止并保留 `NOT_VERIFIED` 原结果。最后独立原生键盘补验通过，使用 `Page.bringToFront`、`DOM.focus` 和带回车文本的真实CDP键盘事件。

完整综合判定见 [combined-browser-verdict.json](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/combined-browser-verdict.json)，它分别引用原始失败结果、已完成检查、响应式截图和后续键盘通过证据；未覆盖任何失败记录。此前主浏览器工具的资产路径错误沿用准确记录，实际浏览器使用现有独立 Edge CDP 上下文，结束均已关闭。

## 9. 前后截图

实施前截图来自上一轮**实际 Edge 渲染、合成API回放**审计，逐字节复制到 `r1-evidence/before` 并记录来源；它们不是线上客户数据。实施后分为 `after-synthetic` 与 `after-isolated-04`，不混称。

| 页面 | 实施前 | 实施后 |
|---|---|---|
| 管理员桌面深色首页 | [之前](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/before/14-dashboard-admin-1440-dark.png) | [之后：合成多状态](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-synthetic/dashboard-admin-1440-dark.png) |
| 管理员390浅色首页 | [之前](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/before/15-dashboard-admin-390-light.png) | [之后：隔离真实API](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-isolated-04/13-live-admin-dashboard-390-light.png) |
| 预约列表1440浅色 | [之前](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/before/21-bookings-1440-light.png) | [之后：只有摘要/详情](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-synthetic/bookings-1440-light.png) |
| 成员管理390深色 | [之前](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/before/29-team-390-dark.png) | [之后](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-synthetic/team-390-dark.png) |
| 确认后订单结果 | — | [Booking3→Order1](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-isolated-04/06-booking-confirmed-real-order-1440-light.png) |
| staff只读订单 | — | [隔离真实API](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-isolated-04/08-staff-readonly-order-1440-light.png) |

其他截图、尺寸、路径、来源及hash在 [合成截图manifest](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-synthetic-manifest.json)、[截图校验](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/after-synthetic-validation.json)、[原生键盘记录](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/keyboard-browser.json)。已实际查看代表图，包含工作台、列表、成员、订单结果、staff、空/错状态。

## 10. 修改文件

以审计时的文件指纹为基线区分本轮与既有未提交成果；不能把整个Git脏树算作R1变更。共 **41个前端文件：31个既有文件修改、10个新文件**。完整列表与最终SHA见 [source-delta.json](C:/Users/Chase/Desktop/LensFlow/docs/ux/r1-evidence/source-delta.json)。

| 类型 | 文件 | 本轮作用 |
|---|---|---|
| 修改 | [frontend/src/api/business.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/api/business.ts) | 服务器会话关联与逐对象能力判断 |
| 修改 | [frontend/src/components/business/BookingConfirmation.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/BookingConfirmation.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/components/business/BookingConfirmation.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/BookingConfirmation.tsx) | 详情唯一确认、显式选人、只读查单恢复 |
| 修改 | [frontend/src/components/business/BusinessRoute.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/BusinessRoute.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/components/business/BusinessRoute.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/BusinessRoute.tsx) | 写工具挂载前读取真实Order并核验能力 |
| 修改 | [frontend/src/components/business/useBusinessSession.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/useBusinessSession.ts) | 同token权限变化撤下旧私有缓存；拒绝身份不匹配 |
| 修改 | [frontend/src/components/Layout.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/Layout.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/components/Layout.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/Layout.tsx) | 三组角色导航与响应式/键盘 |
| 修改 | [frontend/src/components/ProtectedRoute.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/ProtectedRoute.tsx) | 合法站内深链登录后回程 |
| 修改 | [frontend/src/components/workspace/OrderWorkItem.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/workspace/OrderWorkItem.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/components/workspace/OrderWorkItem.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/workspace/OrderWorkItem.tsx) | 逐对象/角色CTA及安全来源链接 |
| 修改 | [frontend/src/components/workspace/RecentRenditionSummary.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/workspace/RecentRenditionSummary.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/components/workspace/RecentRenditionSummary.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/workspace/RecentRenditionSummary.tsx) | 逐对象/角色CTA及安全来源链接 |
| 修改 | [frontend/src/pages/auth/LoginPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/auth/LoginPage.tsx) | 合法站内深链登录后回程 |
| 修改 | [frontend/src/pages/BookingDetailPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/BookingDetailPage.tsx) | 详情确认、编辑失权撤表单、保留来源 |
| 修改 | [frontend/src/pages/business/BookingsPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/business/BookingsPage.tsx) | 列表仅摘要/详情；保留状态筛选返回 |
| 修改 | [frontend/src/pages/business/CompanyMembersPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/business/CompanyMembersPage.tsx) | 资格设置保存反馈与返回原预约 |
| 修改 | [frontend/src/pages/business/CompanyStatusPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/business/CompanyStatusPage.tsx) | 真实状态/错误/只读概况及审核方说明 |
| 修改 | [frontend/src/pages/photographer/AnalysisResultPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/AnalysisResultPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/DashboardPage.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/DashboardPage.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/pages/photographer/DashboardPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/DashboardPage.tsx) | 按角色分类真实任务，行动与等待分层 |
| 修改 | [frontend/src/pages/photographer/DeliveryLibraryPage.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/DeliveryLibraryPage.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/pages/photographer/DeliveryLibraryPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/DeliveryLibraryPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/DeliveryPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/DeliveryPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/OrderDetailPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/OrderDetailPage.tsx) | 真实对象CTA能力、来源与工具回程；状态机不改 |
| 修改 | [frontend/src/pages/photographer/OrdersPage.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/OrdersPage.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 修改 | [frontend/src/pages/photographer/OrdersPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/OrdersPage.tsx) | 阶段筛选、加载条数及滚动位置恢复 |
| 修改 | [frontend/src/pages/photographer/PhotoEditorPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/PhotoEditorPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/PhotoLibraryPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/PhotoLibraryPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/RetouchPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/RetouchPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 修改 | [frontend/src/pages/photographer/UploadPage.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/UploadPage.tsx) | 现有订单工具的回程/入口能力或成品库标题；业务实现保留 |
| 新增 | [frontend/src/components/business/business-navigation.css](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/business-navigation.css) | 三组角色导航与响应式/键盘 |
| 新增 | [frontend/src/components/business/useBusinessSession.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/components/business/useBusinessSession.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 新增 | [frontend/src/pages/BookingDetailPage.test.tsx](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/BookingDetailPage.test.tsx) | 权限/导航/任务/确认/回程相关回归测试 |
| 新增 | [frontend/src/pages/photographer/dashboard-r1.css](C:/Users/Chase/Desktop/LensFlow/frontend/src/pages/photographer/dashboard-r1.css) | 按角色分类真实任务，行动与等待分层 |
| 新增 | [frontend/src/utils/dashboardTasks.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/dashboardTasks.ts) | 按角色分类真实任务，行动与等待分层 |
| 新增 | [frontend/src/utils/dashboardTasks.test.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/dashboardTasks.test.ts) | 权限/导航/任务/确认/回程相关回归测试 |
| 新增 | [frontend/src/utils/businessNavigation.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/businessNavigation.ts) | 白名单回程、同订单约束、列表位置恢复 |
| 新增 | [frontend/src/utils/businessNavigation.test.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/businessNavigation.test.ts) | 权限/导航/任务/确认/回程相关回归测试 |
| 新增 | [frontend/src/utils/bookingOrder.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/bookingOrder.ts) | 按booking_id查唯一且归属一致的真实Order |
| 新增 | [frontend/src/utils/bookingOrder.test.ts](C:/Users/Chase/Desktop/LensFlow/frontend/src/utils/bookingOrder.test.ts) | 权限/导航/任务/确认/回程相关回归测试 |

## 11. 保留项与尚未解决的交互断点

- 没有新增/改动后端接口、数据库模型、迁移或部署；审计指纹中的627个非前端文件保持一致。首页粒子、全局设计系统、编辑像素算法、草稿保护、Selection CAS、MediaGrant、正式Delivery业务没有修改。
- P0-05～08未实施：订单阶段带的进一步语义调整、复核到选片发布、修图协作状态提交、统一正式交付确认仍是后续独立任务。本轮只改相关工具的合法返回和入口可见性。
- 现有公司状态页是概况/申请状态，没有冒充可编辑企业设置。
- 同时发生预约及订单请求失败时，旧 `ErrorState` 在两个订单分组仍重复出现；没有伪装空数据，但异常页偏长，留作后续小幅收敛。
- staff空图库的既有通用说明仍提及上传后的展示效果；上传控件已隐藏，后续可进一步替换为只读身份文案。
- 既有列表读取量/分页能力没有扩展；首页是已授权数据的有限任务摘要，不宣称平台全量统计或紧急度预测。
- 没有进行真实用户无文档盲测、长期性能采样、此次公网角色验收或原生端回归。它们保持 `NOT_VERIFIED`。
- 原本地前端5188仍可查看当前源码呈现；隔离验收5192已停止。现网认证窗口/账号访问沿用原有条件，本轮没有续开短信窗口或使用管理员代替普通客户。

本轮停止在已授权的本地P0-01～04；公网发布需要另行评审和批准。
