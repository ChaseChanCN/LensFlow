# LensFlow Dashboard Refinement R2

日期：2026-11-07。源码：主工作树 LensFlow；页面：/dashboard。本轮在已有 Dashboard Blueprint 上做局部精修，没有重新设计信息架构或全局顶栏。

## 完成结果

- 保留全局顶栏、抽屉、角色任务中心、业务概况、四类资源、真实订单轨迹、私有照片封面、鼠标光晕及返回上下文。
- 业务资源改为横向图标与内容分组。1440px 实测原卡片高度约 228–234px；精修后常规卡约 130px，含成品状态的影像卡约 171px。资源区去掉与任务中心重复的待办数字，加入少量真实次入口。
- “最近成品”收进“影像与交付”。成功空数据只显示一句与修图任务相关的说明；加载和失败仍保留真实状态及重试。已保存版本仍链接到所属订单成品库，不将保存成品称为正式交付。
- 工作轨迹加入最近90天／近一年切换，保留默认一年。切换仅重新聚合已读取事件，不请求新时间线；清除旧日期选择，保留可用键盘入口。90天网格使用紧凑宽度及邻接日期说明，避免短区间被拉成巨大方块。
- 成功无事件时收起空网格和色阶，只显示真实零事件摘要与说明。接口全部失败显示错误和重试，部分失败显示统计不完整，不把失败写成无活动。
- 公司概况只计算当前公司记录；本人 NULL-company 历史订单在任务中继续保留，另以“本人历史 · 未关联公司”说明，排除于上方公司概况。未改变原授权规则。
- 复用 LandingPage 的 material 色彩、圆角、细描边和克制排版；主资源链接与次入口层级不同，统一原有 ConsoleIcon，保留 Hover／Focus 和光晕。真实摄影缩略图保留于可以继续工作的订单行。

## 修改范围

以下为相对本轮快照的实际变更，完整补丁见 [r2.patch](dashboard-r2-evidence/r2.patch)。

| 文件 | 修改 |
| --- | --- |
| frontend/src/pages/photographer/DashboardPage.tsx | 紧凑资源结构、次入口、成品摘要嵌入、公司与历史范围说明 |
| frontend/src/pages/photographer/dashboard-blueprint.css | 局部密度、链接层级、图标底座、分隔、响应式与焦点样式；移动端保留业务范围标签 |
| frontend/src/components/workspace/RecentRenditionSummary.tsx | 可选 compact 模式，沿用原查询及鉴权 |
| frontend/src/components/workspace/WorkActivity.tsx | 时段切换、清楚的事件口径、空记录收拢、90天日期详情排列 |
| frontend/src/components/workspace/work-activity.css | 时段控件、网格密度、说明排布、移动端限制溢出 |
| frontend/src/utils/workActivity.ts | 参数化90／365个自然日期；原租户／事件归属过滤不变 |
| frontend/src/pages/photographer/DashboardPage.test.tsx | 公司与历史概况隔离、资源入口、紧凑成品呈现 |
| frontend/src/components/workspace/RecentRenditionSummary.test.tsx | 成功空成品不产生孤立标题 |
| frontend/src/components/workspace/WorkActivity.test.tsx | 时段计数、无额外请求、日期焦点、空／失败区分 |
| frontend/src/utils/workActivity.test.ts | 90／365自然日边界、时区、首尾纳入与未来排除 |

Layout／全局导航、Orders、PhotoEditorPage、DashboardOrderTask、LandingPage、dashboardTasks 权限分类及全部 backend/app 文件与 R2 开始快照相同。没有新UI库、数据库迁移、生产写入、提交或推送。

## 工作轨迹真实数据口径

数据仍来自现有 OrderTimeline API。按订单最近更新时间排序后，最多读取最近30个已授权订单，每次最多并行读取2个时间线。当前对象的 updated_at 只参与候选排序，不转换成活动事件，也不从订单当前状态推导历史次数。

- 个人：本人负责的当前公司及本人明确归属的 NULL-company 订单；仅计入 actor_id 等于本人ID的真实事件。
- 公司：仅当前公司订单，允许公司管理员与只读员工按现有规则读取。事件可能包含客户选片与反馈，因此标签为“本公司订单活动”，不声称全部属于团队成员创作。
- 事件按ID去重，要求 event.order_id 与读取的订单一致；归属或日期无效的事件排除。所有日期按 Asia/Shanghai 自然日计算，后端无时区时间按原实现的UTC规则解释。
- 摘要使用“个有记录日期”“条订单时间线事件”。来源披露包含读取订单数、最多30个限制及失败状态。尚未记录的草稿保存、照片编辑、分析完成、成品生成及成员审批不纳入。
- 时间窗口以组件挂载时的上海日期为准，跨午夜长时间停留需要刷新页面更新。读到的订单或事件范围不等于完整公司历史。

隔离账户真实持久化时间线读取结果：管理员个人一年25条／5个日期，90天20条／4个日期；本公司一年64条／8个日期，90天48条／6个日期；摄影师个人一年20条／5个日期，90天16条／4个日期。所有数字均为本地合成验收记录，不是实际经营指标。

实际后端日志：同一范围切换一年→90天前后，timeline请求累计数均为36，证明时段切换未增加时间线请求。见 [browser-layout.json](dashboard-r2-evidence/browser-layout.json)。

## 角色与范围

| 身份 | 首页与资源 | 活动范围 |
| --- | --- | --- |
| 公司管理员 | 本公司业务任务、成员提醒、公司资源；本人历史订单另标识 | 个人／本公司订单活动；公司统计排除NULL-company订单 |
| 摄影师 | 本人负责订单、已有授权预约、成品库与工作室状态；无成员审核 | 仅个人活动，actor_id匹配本人 |
| staff员工 | 本公司只读动态与详情，隐藏上传／修图／交付发布／成品库写入口／成员审核 | 本公司订单活动，只读 |
| 未入驻／待审批／平台管理员 | 原有Company Status与独立平台工作区边界沿用 | 本轮未扩展权限或跨公司聚合 |

本轮浏览器实际登录了公司管理员、摄影师、staff及一个无订单的新工作室管理员。其他身份边界沿用此前实现和本轮已有相关测试，没有把未重新进行的角色浏览器验证记为R2新证据。

## 验收

浏览器访问实际 http://127.0.0.1:5173 ，使用主树 Vite 源码与真实 FastAPI。数据库及 uploads 位于仓库外新建R2隔离目录，复制自此前合成验收环境，并增加一个空工作室合成账户。未连接真实公司或云端业务。

| 检查 | 结果与证据 |
| --- | --- |
| 1440／1280／390、浅／深主题 | 管理员6组截图，摄影师与staff分别检查3宽度×2主题。页面 scrollWidth 等于 viewport；一年网格仅容器内滚动，90天网格可在390px完整显示。见 [布局记录](dashboard-r2-evidence/browser-layout.json)。 |
| 抽屉／键盘 | 管理员、摄影师、员工导航按角色显示。Escape关闭抽屉后焦点回到入口。日期点击可读说明，ArrowLeft移动一周，切换周期清除越界选择。 |
| 任务／返回 | 预约900详情→返回工作台；历史订单710→真实PhotoWorkbench与私有预览→订单710→工作台。员工707详情只读且可返回。未发布交付或执行成员变更。 |
| 资源 | 进行中项目进入真实Orders并选中进行中；成品库进入真实空状态；团队资源链接为带returnTo的成员管理页，实际点击和返回可用。 |
| 失败／重试 | 仅隔离服务对timeline强制503：显示错误且无成功摘要；90天切换保持错误；移除故障后点击重试恢复20条个人事件。 |
| 无活动 | 无订单工作室成功读取0/0订单，真实零事件摘要、收起空网格，无成品独立标题。 |
| 光晕 | 实际交互观察到原有 data-cursor-glow=active，Focus边框清晰。 |
| TypeScript／Vite | npm run build通过，含tsc -b：[日志](dashboard-r2-evidence/build-final.log)。 |
| 相关Vitest | 7文件78项全部通过；最终空状态调整后再跑3个受影响文件33项通过：[78项](dashboard-r2-evidence/vitest-final.log)、[33项](dashboard-r2-evidence/vitest-empty-final.log)。含Orders及PhotoEditor回归。jsdom提示未实现scrollTo，实际返回和滚动通过浏览器检查。 |
| 项目Lint | npm run lint执行Oxlint，退出0；6条既有警告来自DarkroomVideoBackground、Checkbox、ParticlePortrait与AssetGrid，无本轮新增警告：[日志](dashboard-r2-evidence/lint-final.log)。 |
| 最终控制台 | 新建标签重新加载后warning/error为空：[记录](dashboard-r2-evidence/browser-console-final.json)。故障注入期间的预期503不计为最终正常状态。 |
| 源码／原数据 | 检查426个源文件；只有10个计划内文件变更。原Git状态条目无消失，HEAD未变。19个原.demo数据文件哈希完全一致：[审计](dashboard-r2-evidence/source-audit.json)。 |

## 截图

精修前：[首页](dashboard-r2-evidence/before-1440-light.png) · [资源尾部与轨迹](dashboard-r2-evidence/before-resources-light.png)。前图没有完整呈现四张资源卡，尺寸对比来自修改前后真实DOM测量，不声称拥有完整同位置前后截图。

精修后：[1440浅](dashboard-r2-evidence/1440-light.png) · [1440深](dashboard-r2-evidence/1440-dark.png) · [1280浅](dashboard-r2-evidence/1280-light.png) · [1280深](dashboard-r2-evidence/1280-dark.png) · [390浅](dashboard-r2-evidence/390-light.png) · [390深](dashboard-r2-evidence/390-dark.png)。

资源：[1440浅](dashboard-r2-evidence/resources-1440-light.png) · [1440深](dashboard-r2-evidence/resources-1440-dark.png) · [390浅](dashboard-r2-evidence/resources-390-light.png)。

轨迹：[90天深色](dashboard-r2-evidence/activity-90-dark.png) · [移动90天](dashboard-r2-evidence/activity-390-dark.png) · [移动一年](dashboard-r2-evidence/year-390-light.png) · [无活动](dashboard-r2-evidence/empty-final.png) · [接口失败](dashboard-r2-evidence/activity-error.png)。

角色与工作流：[摄影师浅色](dashboard-r2-evidence/photographer-light.png) · [摄影师深色](dashboard-r2-evidence/photographer-dark.png) · [员工浅色](dashboard-r2-evidence/staff-light.png) · [员工移动深色](dashboard-r2-evidence/staff-390-dark.png) · [真实修图](dashboard-r2-evidence/editor-return.png)。截图均为隔离合成账户与仓库测试图片。

## 运行交付与限制

验收结束，按记录的命令行、父进程和隔离目录核对后停止R2服务，恢复日常.demo环境：5173使用主工作树源码，8000复用既有.demo数据。未执行迁移或seed。前端、/health及/ready均200；原数据哈希不变。浏览器退出合成账户、恢复默认尺寸，停在工作台登录入口。见 [恢复检查](dashboard-r2-evidence/runtime-restored.json)。

外部快照与隔离环境：C:/Users/Chase/LensFlow-Recovery/20261107-dashboard-r2。没有整仓stash/reset/clean、盲目覆盖、commit或push。

本轮完成局部界面精修、前端测试与有界本地业务验收。没有生产数据库修改、云端发布、真实客户经营统计或短信／微信／OBS验证。工作轨迹仍只覆盖可读取的订单时间线；未新增事件采集、历史补录或后台聚合接口。文档／费用／工单／通知的原有受控说明沿用，未将其扩写为尚不存在的服务。
