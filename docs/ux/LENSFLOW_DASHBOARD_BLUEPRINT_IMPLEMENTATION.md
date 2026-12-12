# LensFlow Dashboard Blueprint 实施记录

## 范围与结果

本轮按补充蓝图完成全局工作台顶栏、真实角色导航抽屉、/dashboard 任务中心、业务资源面板与“工作轨迹”。没有扩展后端 schema、迁移生产数据库或重写 Orders、PhotoWorkbench、Company Status 的实现。

顶栏现在使用菜单、LensFlow 品牌、紧凑工作台入口、文档/费用/工单、通知和实际昵称头像。文档提供当前工作区的真实使用指引；费用、工单和通知显示“尚未开通”，不产生虚假金额、数量或未读徽标。抽屉使用现有 modalManager，支持 Escape、遮罩关闭、焦点陷阱、焦点恢复、背景 inert 与滚动锁，并按平台、业务管理、组织管理和角色显示入口。

Dashboard 第一屏按任务优先：待确认预约、需要当前身份推进的订单、只读员工订单动态、等待与安排，以及范围明确的业务概况。订单任务复用真实订单权限和照片目录；照片加载失败可重试，已授权照片显示私有封面，修图入口带有订单上下文。资源区只保留预约、订单、影像交付、团队工作室四类真实入口。

工作轨迹读取现有 GET /api/v1/orders/{id}/timeline，最多选取最近 30 个已授权订单，以并发 2 读取时间线；按固定 Asia/Shanghai 时区把后端 UTC 时间线事件归档到近一年自然日期网格。管理员可在“我的活动”和“本公司订单活动”之间切换；摄影师只有本人活动，员工只有当前公司只读活动；历史 NULL-company 订单不会加入公司视图。事件归属、订单归属、重复 ID、日期无效和读取失败均经过校验，失败不显示成零活动。页面说明当前只覆盖订单时间线，未把 updated_at 推导为历史事件，也未计入草稿保存、分析完成、成品生成及成员审批。

## 修改文件

- frontend/src/components/Layout.tsx
- frontend/src/components/Layout.test.tsx
- frontend/src/components/workspace/ConsoleIcon.tsx
- frontend/src/components/workspace/console-navigation.css
- frontend/src/components/workspace/DashboardOrderTask.tsx
- frontend/src/components/workspace/WorkActivity.tsx
- frontend/src/components/workspace/work-activity.css
- frontend/src/components/workspace/WorkActivity.test.tsx
- frontend/src/components/workspace/useDashboardPosition.ts
- frontend/src/pages/photographer/DashboardPage.tsx
- frontend/src/pages/photographer/DashboardPage.test.tsx
- frontend/src/pages/photographer/OrdersPage.test.tsx
- frontend/src/pages/photographer/dashboard-blueprint.css
- frontend/src/utils/workActivity.ts
- frontend/src/utils/workActivity.test.ts

## 实际浏览器证据

截图中的公司、账号、订单、活动和照片均为隔离验收数据，通过当前真实后端接口读取，不代表日常业务或商用成果。隔离验收运行在本地 5173/8000，使用独立 SQLite、uploads 和服务进程；日常 .demo 服务在验收结束时恢复。证据图像位于 docs/ux/dashboard-blueprint-evidence/：

- 1440-light.jpg, 1440-dark.jpg：桌面浅色/深色。
- 1280-light.jpg, 1280-dark.jpg：中等桌面浅色/深色。
- 390-light.jpg, 390-dark.jpg：手机浅色/深色，页面宽度保持 390，热力图在内部滚动。
- desktop-drawer.jpg, 390-drawer.jpg：抽屉、遮罩与角色入口。
- activity-company.jpg：团队活动口径、日期明细与总数。
- activity-error.jpg：时间线失败显示错误和重试，不显示零统计。
- photographer.jpg, staff.jpg, pending.jpg：摄影师、员工、待审批边界。

浏览器读数确认 1440、1280、390 均无页面横向溢出；抽屉 Escape 后焦点回到菜单按钮；公司管理员团队活动显示已读取订单事件，摄影师只显示本人负责和本人 actor 事件，员工无上传/修图/交付/成员审核入口，待审批账号留在 /company/status。从 Dashboard 修图入口进入真实 PhotoWorkbench 后，照片预览与工具加载，返回按钮回到带 returnTo 的订单上下文。

## 验证结果

- npm run build：通过。
- npx vitest run：9 个相关测试文件、171 项通过；包含 Layout、Dashboard、Orders 导航、活动工具/组件、BusinessRoute、businessNavigation 和 PhotoEditorPage。
- 后端隔离验证：test_company_tenancy.py, test_orders.py, test_photo_access.py, test_photo_edit_draft.py 共 71 项通过，1 条 httpx/Starlette 弃用警告。
- npm run lint：退出码 0；仅保留项目既有 React/Hook/兼容库警告，未新增错误。
- 当前日常服务已恢复：frontend 5173 PID 27436，backend 8000 的实际监听进程由恢复脚本启动。恢复记录在 C:/Users/Chase/LensFlow-Recovery/20261107-emergency/restored-processes.json。
- 外部 baseline 对原有数据库和媒体文件的指纹复核无变化；HEAD 仍为 02eeb17bf3e7c35be9486bf84e0d854098450e81，没有 commit、push、reset、clean 或 stash。

## 未实现和边界

本轮没有虚构费用、工单、通知、经营 KPI 或一年随机活动；没有新增后端活动聚合接口。真实事件覆盖取决于订单时间线已有记录，读取失败、部分订单和缺失事件都在页面标识。平台管理员继续使用独立平台工作区。更广泛的业务重构、订单字段扩展、生产部署、真实通知/费用/工单服务和跨端小程序/鸿蒙改造不在本轮授权范围。


## 证据与复核路径

- 本轮安全核对与图片 SHA-256：[verification.json](dashboard-blueprint-evidence/verification.json)。
- 桌面浅色：[完整截图](dashboard-blueprint-evidence/1440-light.jpg)。
- 桌面深色：[完整截图](dashboard-blueprint-evidence/1440-dark.jpg)。
- 活动公司口径：[截图](dashboard-blueprint-evidence/activity-company.jpg)。
- 接口失败：[截图](dashboard-blueprint-evidence/activity-error.jpg)。
- 外部备份、原始日志和基线：C:/Users/Chase/LensFlow-Recovery/20261107-dashboard/。

最终构建再次通过；最后一次小范围复核 4 个测试文件、45 项通过。完整 9 文件/171 项回归结果仍保留于 vitest-final.log；少量 jsdom scrollTo 未实现提示不影响断言通过，实际返回行为通过浏览器检查。

真机触摸、屏幕阅读器、Firefox/Safari、生产规模订单量和生产部署未在此次验证范围内；没有把这些覆盖声称为已完成。本轮使用现有订单时间线，因此长期高订单量下的服务端聚合可以另行设计。
