# LensFlow Dashboard Composition R3 · 本地交互候选

日期：2026-11-07。源码：主工作树。正式页面仍为 `/dashboard`（R2）；R3 为 `/dev/dashboard-r3`。

## 打开与比较

- [打开 R3 候选](http://127.0.0.1:5173/dev/dashboard-r3)
- [打开 R2 正式工作台](http://127.0.0.1:5173/dashboard)
- R3 页面上方有“对照 R2 正式工作台”链接。原全局顶栏及抽屉保持原实现。
- 只有 Vite 开发模式且 hostname 为 localhost、127.0.0.1 或 IPv6 loopback 时才挂载候选路由。登录、BusinessRoute、业务身份及对象授权照常生效。
- 当前5173／8000已恢复原 `.demo` 本地服务与原数据。用户使用既有本地账户登录；未登录会进入带 R3 returnTo 的登录页。截图合成账户不属于恢复后的日常数据库。

## 构图与比较

R2 第一屏是一个 Grid 行：左侧整块任务，右侧概况／管理员提醒／等待事项纵向堆叠。资源区排在整个 Grid 行之后，行高由右侧最长列决定。1440px 管理员同数据实测，左侧底部853.76px、右侧底部1072.25px，形成218.49px空余断层。

R3 将概况收为页头下方的轻量横带，主工作区由“真实摄影项目＋紧凑待办”组成；成员提醒位于工作区下方，等待与安排变成独立横向进度带。资源不再被右侧长列阻挡。没有负margin、绝对定位补洞或固定空白占位。

| 同一管理员数据、1440px | R2 | R3 |
| --- | ---: | ---: |
| 左／右主区域底部 | 853.76／1072.25px | 819.51／819.51px |
| 一侧空余断层 | 218.49px | 同排底部对齐 |
| 业务资源顶部 | 1110.25px | 972.67px |
| 业务资源区高度 | 376.08px | 238.55px，含标题及成品空说明 |

这些尺寸仅描述合成管理员场景。摄影师少任务场景下，R3 为照片保留更多空间，其资源顶部可能比R2更靠后；目标是明确摄影焦点及完整空间关系，不是使所有角色页面一律最短。

![1440浅色：左R2，右R3](dashboard-r3-evidence/comparison-1440-light.png)

![1440深色：左R2，右R3](dashboard-r3-evidence/comparison-1440-dark.png)

## 摄影项目与回退

先使用原 dashboardScope、订单分类器及 hasOrderWriteAccess 筛选，再按最近活动时间选择最多6个候选，读取真实catalog。仅具有照片且归属匹配、可写的活动订单才成为焦点。封面使用既有 ThumbnailPool／useThumbnail 的私有512px资源，metadata与thumbnail并发仍各限制2个，没有公开图片URL或独立缓存。

- 当前选择涵盖已有可执行任务中的上传／复核／修图阶段。分析中等系统等待订单继续留在等待区，没有新增紧急程度。
- 焦点展示真实封面、订单ID、阶段、公司／本人历史范围及进入现有 PhotoWorkbench 的动作。焦点从其余首页任务中排除。
- 其余任务复用 DashboardOrderTask，保留私有封面、真实主操作和权限判断。新增 returnTo 参数默认仍为 `/dashboard`。
- 管理员样本选择本人历史订单710时明确标注“本人历史 · 未关联公司”；摄影师样本选择当前公司订单705。
- 无照片、staff或无合格订单时使用完整任务布局，不填入装饰摄影图。最多检查6个候选，因此未显示焦点不代表所有更早订单均无照片。
- metadata错误显示重试，不宣称无照片；403触发重新核验业务身份。封面错误有独立重试。

四类资源收在一个带分隔的目录表面，每组一个主入口。采用原图标、品牌色、圆角、细描边、Focus和鼠标光晕。最近成品沿用紧凑组件，成功空数据仅一句任务相关说明，没有孤立标题。

## 工作轨迹与真实范围

复用原 WorkActivity 及聚合，R3仅启用可选 compactExplanation，默认R2说明不变。始终可见“仅已读取订单时间线”、当前范围、读取订单数和最多30个限制；完整范围与未记录事件位于可键盘打开的原生 details。90天／一年、个人／本公司范围、上海自然日、日期键盘、部分失败和全部失败处理保留。

- 最多读取最近30个已授权订单，每次并行2个时间线。
- 个人仅计本人负责的当前公司及本人NULL-company订单中 actor_id 匹配的事件；公司仅计当前公司订单且可能包含客户操作，排除NULL-company历史订单。
- 未计入草稿保存、照片编辑、分析完成、成品生成、成员审批。updated_at只用于排序，不生成活动事件。
- 时间窗口按页面打开时上海日期计算，跨午夜仍需刷新。没有新增后端聚合API或数据库迁移。

## 浏览器证据

所有截图来自真实5173 React应用与真实FastAPI。数据库及uploads位于仓库外R3隔离目录；账户、订单、预约和时间线为持久化合成验收记录，图像为仓库既有JPEG样本。这些证据不表示真实客户或经营数据。

| 角色／场景 | 浅色对照 | 深色对照 |
| --- | --- | --- |
| 管理员1440 | [R2](dashboard-r3-evidence/r2-admin-1440-light.png)／[R3](dashboard-r3-evidence/r3-admin-1440-light.png) | [R2](dashboard-r3-evidence/r2-admin-1440-dark.png)／[R3](dashboard-r3-evidence/r3-admin-1440-dark.png) |
| 管理员1280 | [R2](dashboard-r3-evidence/r2-admin-1280-light.png)／[R3](dashboard-r3-evidence/r3-admin-1280-light.png) | [R2](dashboard-r3-evidence/r2-admin-1280-dark.png)／[R3](dashboard-r3-evidence/r3-admin-1280-dark.png) |
| 管理员390 | [R2](dashboard-r3-evidence/r2-admin-390-light.png)／[R3](dashboard-r3-evidence/r3-admin-390-light.png) | [R2](dashboard-r3-evidence/r2-admin-390-dark.png)／[R3](dashboard-r3-evidence/r3-admin-390-dark.png) |
| 摄影师1440 | [R2](dashboard-r3-evidence/r2-photographer-1440-light.png)／[R3](dashboard-r3-evidence/r3-photographer-1440-light.png) | [R2](dashboard-r3-evidence/r2-photographer-1440-dark.png)／[R3](dashboard-r3-evidence/r3-photographer-1440-dark.png) |
| 摄影师1280 | [R2](dashboard-r3-evidence/r2-photographer-1280-light.png)／[R3](dashboard-r3-evidence/r3-photographer-1280-light.png) | [R2](dashboard-r3-evidence/r2-photographer-1280-dark.png)／[R3](dashboard-r3-evidence/r3-photographer-1280-dark.png) |
| 摄影师390 | [R2](dashboard-r3-evidence/r2-photographer-390-light.png)／[R3](dashboard-r3-evidence/r3-photographer-390-light.png) | [R2](dashboard-r3-evidence/r2-photographer-390-dark.png)／[R3](dashboard-r3-evidence/r3-photographer-390-dark.png) |
| 员工1440 | [R2](dashboard-r3-evidence/r2-staff-1440-light.png)／[R3](dashboard-r3-evidence/r3-staff-1440-light.png) | [R2](dashboard-r3-evidence/r2-staff-1440-dark.png)／[R3](dashboard-r3-evidence/r3-staff-1440-dark.png) |
| 员工1280 | [R2](dashboard-r3-evidence/r2-staff-1280-light.png)／[R3](dashboard-r3-evidence/r3-staff-1280-light.png) | [R2](dashboard-r3-evidence/r2-staff-1280-dark.png)／[R3](dashboard-r3-evidence/r3-staff-1280-dark.png) |
| 员工390 | [R2](dashboard-r3-evidence/r2-staff-390-light.png)／[R3](dashboard-r3-evidence/r3-staff-390-light.png) | [R2](dashboard-r3-evidence/r2-staff-390-dark.png)／[R3](dashboard-r3-evidence/r3-staff-390-dark.png) |
| 无照片1440 | [R2](dashboard-r3-evidence/r2-no-photo-1440-light.png)／[R3](dashboard-r3-evidence/r3-no-photo-1440-light.png) | [R2](dashboard-r3-evidence/r2-no-photo-1440-dark.png)／[R3](dashboard-r3-evidence/r3-no-photo-1440-dark.png) |
| 无照片1280 | [R2](dashboard-r3-evidence/r2-no-photo-1280-light.png)／[R3](dashboard-r3-evidence/r3-no-photo-1280-light.png) | 未单独拍摄 |
| 无照片390 | [R2](dashboard-r3-evidence/r2-no-photo-390-light.png)／[R3](dashboard-r3-evidence/r3-no-photo-390-light.png) | 未单独拍摄 |

其他证据：[资源与工作轨迹](dashboard-r3-evidence/r3-admin-resources-1440-light.png)、[真实编辑器](dashboard-r3-evidence/r3-editor-real.png)、[90天公司活动与详情](dashboard-r3-evidence/r3-activity-90-company.png)、[活动接口失败390](dashboard-r3-evidence/r3-activity-failed-390.png)、[无活动1440](dashboard-r3-evidence/r3-empty-1440-light.png)、[无活动390](dashboard-r3-evidence/r3-empty-390-light.png)。

## 验收结果

| 检查 | 实际结果 |
| --- | --- |
| 三角色×三宽度×深浅主题 | R2／R3同尺寸截图齐全。已记录整页scrollWidth等于viewport；一年网格仅容器内滚动。 |
| 编辑与返回 | R3历史710→真实PhotoWorkbench与私有预览→订单710→R3，实际URL恢复；未编辑或发布业务。预约900详情也可返回R3。 |
| staff | 无摄影焦点、成员审核、上传／修图／发布入口；订单707详情明确只读并可返回R3。 |
| 资源 | 成品库真实挂载并显示真实空状态，保存版本与正式交付边界保持。其他资源使用现有业务路由及returnTo。 |
| 抽屉键盘 | 按角色显示原导航；Escape关闭后焦点回到入口。 |
| 活动交互 | 管理员个人90天20条、本公司90天48条；日期ArrowLeft从11月7日移至10月31日，details可打开读取限制。 |
| 空／失败 | 无照片711保留上传动作且无焦点；空工作室0/0订单显示0事件并收起网格。隔离时间线503显示失败，90天切换保持错误；移除故障后重试恢复摄影师16条事件。 |
| Vitest | 7文件135项通过，含R3、R2、工作轨迹、导航、Orders、PhotoEditor。jsdom有既有scrollTo未实现提示，无失败或未处理异常。 |
| TypeScript／Vite | npm run build通过，包含tsc -b。生产未生成R3候选组件／CSS chunk，候选路由不挂载；导航模块中的候选路径受恒false开发判断限制。 |
| Lint | npm run lint使用Oxlint，exit0；6条既有警告，无新增R3警告。 |
| 控制台 | 未观察到R3运行错误；复用会话保留一条LandingPage的three.js旧构建弃用警告，见browser-console.json。 |

## 实际文件与保护

修改4个既有文件：App.tsx（开发路由）、businessNavigation.ts（本地开发返回路径）、DashboardOrderTask.tsx（可选returnTo，默认R2）、WorkActivity.tsx（可选精简说明，默认R2）。

新增6个源文件：DashboardR3Preview.tsx、dashboard-r3.css、DashboardR3Preview.test.tsx、R3FeaturedProject.tsx、useR3Project.ts、dashboardPreviewNavigation.test.ts。R3 CSS全部限定在 `.dashboard-r3` 下。

445个既有源／数据文件快照比对：无文件丢失，仅上述4个既有文件变化。DashboardPage.tsx和dashboard-blueprint.css逐字节不变；Layout／顶栏、Orders、PhotoEditor／PhotoWorkbench、LandingPage、权限分类、活动聚合和backend/app不变。19个原.demo/data文件哈希不变，HEAD不变，原Git状态条目全部保留。没有stash／reset／clean、commit／push或部署。

停止服务前核对命令、父进程和隔离目录；验收后恢复原.demo，不迁移、不重新seed。外部快照和隔离运行数据位于 `C:/Users/Chase/LensFlow-Recovery/20261107-dashboard-r3`。

[源码保护](dashboard-r3-evidence/source-audit.json) · [本轮补丁](dashboard-r3-evidence/r3.patch) · [135项测试](dashboard-r3-evidence/vitest-final.log) · [构建](dashboard-r3-evidence/build.log) · [Lint](dashboard-r3-evidence/lint.log) · [浏览器尺寸](dashboard-r3-evidence/browser-layout.json)

本轮交付为可交互构图候选，尚未替换R2。真实云端客户业务、生产部署、物理触摸和读屏器体验未验证。
