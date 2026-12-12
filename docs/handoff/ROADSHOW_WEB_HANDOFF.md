# Roadshow B2B2C — Web handoff

日期：2026-11-03。共享契约：`ROADSHOW_API_CONTRACT.md`。

后续协调更新：Roadshow及管理员可预约API补丁已分别获批并在ECS上线，5188已连接当前HTTPS API。真实B User6注册、公司1审批及微信预约→企业可见已由实际界面/用户确认。管理员可单独设置自己的“允许客户预约”，身份保持company_admin；新PATCH仅接受严格布尔值，不承担身份审核。35项后端、16项前端及8项真实Edge/独立API检查通过；部署回执见主项目 `ROADSHOW_BOOKABILITY_FIX.md`。真实User6已自行开启保存，用户确认B端和手机微信均可见，公开API独立读回包含6。下文初次本地验收的历史边界不代表当前API未上线，公网Web静态发布仍未执行。

本轮 Web 定义为企业工作区。代码沿用现有认证 Axios、JWT 会话恢复/注销、TanStack Query、LensFlow 设计系统和摄影工作台，不涉及服务器配置、短信实际发信或首页粒子算法。

## 已实现

- 企业短信登录调用 `POST /business/login`，企业短信注册调用 `POST /business/register`。注册时必须创建公司申请或选择已审核公司申请加入；不提供公开角色选择，不把客户身份转换为 B 端成员。
- 平台管理员继续使用已有密码兼容入口。客户登录结果不装入 Web 企业会话。
- `BusinessRoute` 在原 `ProtectedRoute` 的 `/auth/me` 核验后读取 `/business/session`。待审核/停用/暂停公司不能挂载企业数据页面；公司管理员不继承平台审批权限。
- 公司状态页支持创建/加入、查看审核说明、拒绝后的重新申请、手动刷新审核结果。公司获批后进入原有 Dashboard。
- 平台公司审核页支持按状态查询、通过/拒绝/暂停/恢复；提交观察到的 `expected_status`，显示真实 API 冲突，拒绝原因必填、最长 1000 字。
- 成员页支持本公司待加入员工审批、员工/摄影师角色设置、可预约开关、停用。管理员不能通过该页公开提权或降权创始管理员；被拒绝/停用人员须重新申请，不显示后端不接受的“直接激活”。
- 预约管理、Dashboard、预约详情复用统一确认控件；管理员选择本公司目录中的摄影师，摄影师只能接受为自己，目录加载/失败时不猜测默认人物。
- Staff 只读订单及内嵌照片；隐藏上传、修图和照片编辑链接。图库标记、灯箱、分析复核和成品库等带写入/导出能力的工作区使用写权限门禁。
- 显式历史访问保留：`company_id=null` 且本人拥有的历史订单可继续操作。若已成为只读员工，写路由会读取当前真实 Order，核验 NULL 公司和本人摄影师归属；不能凭一个 `legacy_access_available` 标志取得租户订单写权限。
- B 端修图协作页移除客户反馈提交和“确认全部修图”操作，保留摄影师上传预览及读取客户反馈；正式客户确认留在原生 C 端。

## 路由

新增：`/company/status`、`/company/members`、`/platform/companies`、`/bookings`。

保留摄影业务路由 `/dashboard`、`/orders/*`、`/bookings/:id`、`/delivery-library`，统一使用企业会话门禁。`/orders/:id/selection` 改为 B 端选片状态读取页，不再代替客户提交；`/orders/:id/delivery` 使用 photographer 模块中的企业交付页。

移除 App 路由和入口：`/client`、`/booking` 及客户页面导入。历史 `src/pages/client` 源文件及其未提交内容保留在工作树，未挂入 App、不作为发布页面，避免删除既有工作成果。后台 C 端 API 未删除。Landing 的客户预约入口改为企业入驻入口；未修改粒子实现。

## 文件

- API/类型：`frontend/src/api/business.ts`、`api/client.ts`、`api/bookings.ts`、`api/orders.ts`、`types/index.ts`。
- 门禁与公司控件：`components/business/BusinessRoute.tsx`、`useBusinessSession.ts`、`CompanyChoiceFields.tsx`、`BookingConfirmation.tsx`。
- 公司页面：`pages/business/CompanyStatusPage.tsx`、`PlatformCompaniesPage.tsx`、`CompanyMembersPage.tsx`、`BookingsPage.tsx`、`SelectionManagementPage.tsx`。
- 页面集成：`App.tsx`、`components/Layout.tsx`、`pages/auth/LoginPage.tsx`、`RegisterPage.tsx`、`pages/LandingPage.tsx`、`pages/BookingDetailPage.tsx`、`pages/photographer/DashboardPage.tsx`、`OrderDetailPage.tsx`、`RetouchPage.tsx`、`DeliveryPage.tsx`、`components/order-photos/OrderPhotoManager.tsx`、`OrderPhotoThumbnail.tsx`、`components/effects/quickActionItems.ts`。
- 测试：企业注册/登录、公司审批/成员审核、业务路由、预约分配、订单工作区/只读图库、Retouch B 端边界、Layout/Dashboard/原有流程适配测试。

此清单针对本次企业接入；工作树还包含此前已有未提交改动，未重置或提交它们。

## 验证

已实际执行 `npm run build`（TypeScript + Vite）和 `npm run lint`，均退出 0。Lint 保留 4 项既有警告：ParticlePortrait、DarkroomVideoBackground 两项、AssetGrid；未扩大范围处理。

已执行 16 套相关 DOM 回归：164 passed / 0 failed，62.12 秒。最终完整前端回归：77 个测试文件、494 passed / 0 failed / 0 skipped，186.53 秒。首轮旧断言的失败与修复证据保留，未将失败或跳过计为通过。全量包含保留的历史组件测试，其通过不表示 C 端页面仍挂在 Web 中。

最终日志：`docs/handoff/roadshow-evidence/web/vitest-full-final.txt`、`vitest-related-final.txt`、`build.txt`、`lint-final.txt`。测试过程有 React `act` 提醒及 css-tree 既有诊断输出，未作为浏览器 Console 结果。

命令：

```powershell
cd frontend
npm run build
npm run lint
node node_modules/vitest/vitest.mjs run --config vite.config.ts --maxWorkers=1 --no-file-parallelism --reporter=dot
```

不要使用 `test:ui` 代替应用回归：其 design-system 配置只覆盖 UI 组件模式。

## 状态与未验证

- `CODE_COMPLETE`：企业接入和本文件列出的 Web 边界已实现。
- `TEST_VERIFIED`：构建、Lint、164 项相关 DOM 与 494 项全量前端回归已有实际结果。
- 浏览器真实后端交互由主 Agent 在独立回环环境统一验证，本子任务没有将 DOM 测试计为浏览器通过。
- 真实企业短信、云端新公司接口、ECS 发布、微信真机本轮企业预约、HarmonyOS 真机均不由本 Web 子任务宣称通过。
- 原 `http://127.0.0.1:5188` 指向旧 ECS 的 M2-R2 配置保持原样；新后端未获准发布之前，不应使用它验证新企业 API。新增本机 Roadshow Vite 配置由主 Agent 管理。
- 本轮未延长过期 M2-R2 认证试点，没有触发实际短信计费，也没有远端数据库或服务变更。
