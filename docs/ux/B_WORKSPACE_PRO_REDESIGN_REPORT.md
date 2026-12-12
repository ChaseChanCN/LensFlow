# LensFlow 专业B端工作区重构交付

日期：2026-11-06。结论：**本地代码改造完成，三类宽度与深浅主题已通过实际浏览器检查；四条核心旅程使用隔离真实API完成。没有部署服务器。**

## 1. 可打开的成果与边界

- 主项目本地前端：[http://127.0.0.1:5188](http://127.0.0.1:5188)。复用原有 `vite.m2-r2.config.ts` 的HTTPS API代理；正常登录仍受现有服务器认证配置约束，本轮没有开放短信窗口或更改远端配置。
- 可视预览：[工作台](http://127.0.0.1:5194/dashboard)、[订单](http://127.0.0.1:5194/orders)、[公司概况](http://127.0.0.1:5194/company/status)。这是**明确标记的合成API数据**，运行当前产品组件，支持导航/搜索/筛选；业务写入被测试服务拒绝，不能作为云端业务验收。
- 实际业务旅程在5192的独立FastAPI、SQLAlchemy、SQLite、JWT、Mock SMS环境完成；临时数据库和上传目录已清理，5192已停止。没有真实短信、微信或客户数据写入。

状态：`IMPLEMENTED_LOCAL`、`TEST_VERIFIED`、`BROWSER_VERIFIED`；`REMOTE_NOT_DEPLOYED`。公网真实身份验收、原生客户端和长期性能保持 `NOT_VERIFIED`。

## 2. 参考研究及取舍

已核验Linear、Shopify Admin、Stripe、Asana、Pixieset、HoneyBook和Studio Ninja的官方资料/公开素材。完整证据与不能确认的项目见 [B_WORKSPACE_REFERENCE_RESEARCH.md](B_WORKSPACE_REFERENCE_RESEARCH.md)。没有登录竞品账户，不声称亲测其账户内交互。

采用：Linear/Asana的本人任务与分组、Shopify的稳定列及筛选列表、Stripe的对象导航与紧凑上下文、摄影CRM的项目内工作流。没有复制品牌、支付模块、虚构截止时间、拖动改状态或额外统计API。

实施规格在 [B_WORKSPACE_PRO_REDESIGN_SPEC.md](B_WORKSPACE_PRO_REDESIGN_SPEC.md)。沿用已有六份ROADSHOW UX文档和R1权限/确认闭环，不另造全局影像首页。

## 3. 原问题与最终结构

原问题的根因是页面容器和字段组织没有适配任务：订单以封面卡片承担检索，字段位置不稳定；公司状态与申请表平铺，提交和刷新竞争；工作台把行动和等待赋予相近权重；大量英文装饰和页脚占据工作空间。

最终导航仍为：

```text
工作台 → 当前任务和继续工作
业务管理 → 预约管理 / 订单管理 / 成品库
组织管理 → 成员与摄影师（管理员）/ 公司概况与状态
平台管理员 → 独立公司审核
无有效企业 → 申请与成员状态 / 明确本人历史入口
```

当前仅6个企业二级入口，顶部组能表达完整结构；侧栏会持续占用照片/编辑横向空间，没有额外业务收益，因此保留紧凑顶部导航。历史访问不再套“业务管理”经营分组。一级职责、成员权限、公司审核和bookability规则不变。

全局工作区去掉装饰性英文页脚；公共品牌/粒子主页不变。订单与工作台可用到1440px，入驻主体约840px，编辑器单独保留画布宽度和高度空间。所有样式局限在工作区，没有替换token、字体或基础组件库。

## 4. 三个主要页面

### Dashboard

- 紧凑页头说明本公司/本人/只读范围；成员身份和接拍资格分开。
- 主栏依次处理真实待确认预约、需推进订单、拍摄准备中的“继续工作”。每个对象只出现一次，每行一个直接操作。
- 客户选片、分析、客户确认等等待事项放在较低权重侧栏；没有等待数据就不占空侧栏。窄屏自然移到主工作下方。
- staff只看公司动态和只读详情，没有成员审批、确认、上传、修图或正式发布操作；平台管理员继续独立审核。
- 管理员阻碍和待加入成员使用既有成员/目录数据，无假统计；终态继续留在订单已结束视图。
- 订单读取失败只显示一个错误区，修正R1两个订单组重复错误块的问题；失败不显示成零任务。

### Orders

使用结构化列表，桌面固定六列：**订单/关联预约、当前阶段、摄影师编号、下一步、最近更新、主要操作**。一条、十条、百条都沿用同一结构，单条不拉高，不塞填充模块。

- 搜索在已读取授权数据内匹配订单/预约/摄影师编号；阶段与排序组合到URL，回详情再返回仍恢复。
- 提供最近更新、最近创建、编号升/降序；相同时间按ID确定顺序，避免列表跳动。
- 12条起渐进加载，保留已加载条数/位置。百条样本仅先渲染12条，不建立100个图片请求。
- 取消列表逐单读取图库/封面的请求；没有可靠精确照片总数，便省略照片列。没有订单名称/摄影师姓名就不造名称，明确显示关联编号。
- 窄屏把同一记录排成带字段名的纵向结构，不依赖横向滚动。原有详情与当前阶段工具入口保留。

### Company Status

适度宽度的中心业务内容，先说明当前身份，再给合法下一步：

| 状态 | 页面行为 |
|---|---|
| 尚未申请 | 加入/创建两条带审核方说明的路径，再显示对应资料；不出现竞争性的刷新审核按钮 |
| 公司入驻pending | 申请摘要、平台审核方、刷新；不重复显示表单 |
| 加入pending | 明确公司管理员审核，不显示创建/加入表单 |
| 公司rejected | 仅展示真实公司原因，预填原申请并走既有resubmit接口 |
| 成员rejected | 接口没有原因时明确联系管理员，不把公司旧审核说明当成员原因 |
| active | 只读公司/成员概况，明确进入工作区；可预约资格不替换公司管理员身份 |
| suspended | 解释恢复主体，不允许用重建/重新申请绕过暂停 |
| disabled | 说明联系公司管理员后重新申请，不能出现空经营工作台 |
| 有历史对象 | 独立次级入口；不继承企业权限 |

提交成功后读回新状态；未知网络结果/服务端异常转为读回核实，不反复POST。没有虚构审批百分比或审核时间。

## 5. 浏览器中发现并修正的问题

1. 历史用户仍被包在“业务管理”菜单：改为直接“本人历史订单”，重新截图。
2. 上传页把WAITING_UPLOAD映射成confirmed，显示“已确认”：改为读取既有 `ORDER_STATUS_LABELS`，复验显示“待上传”。只修改显示，不修改状态机。
3. 长表单切换后焦点引起页面滚动，首张长截图标题被sticky导航盖住：保留旧图，回页顶重新截图，最终对比使用 `company-create-1280-light-top.png`。
4. 错误场景等待受到原订单默认重试延迟影响：订单改为明确错误/手动重试，记录并捕获真实错误与加载状态。
5. 搜索/排序新增参数必须通过安全回程：扩展原白名单，只允许100字内搜索及已知排序值；非法/外部返回继续拒绝。

键盘在390px实际验证Enter展开、Tab进入预约链接、Escape关闭并回summary。搜索/排序→详情→返回保留 `q=37&sort=id_asc`，证据见 `keyboard-and-return.json`。

## 6. 四条核心旅程

均由真实浏览器IAB操作，不是DOM测试推断。使用普通合成B端身份和独立数据库；SMS传输是Mock，账户及JWT/API/状态变更真实执行。

| 旅程 | 观察到的结果 |
|---|---|
| A 管理员 | 工作台→预约3→显式选择同公司摄影师→一次确认→读回真实Order2→订单详情；没有假设Booking ID=Order ID |
| B 摄影师 | 手机号登录→本人工作→本人Order2→既有“开始/完成拍摄”合法阶段操作→上传工具→返回同一Order与工作台来源 |
| C 企业申请人 | UI注册并创建企业→真正待审摘要→隔离平台API审核→UI刷新已激活→进入企业工作区 |
| D 员工 | 手机号登录→公司工作动态→只读Order2；主区域仅返回按钮，没有上传/阶段推进/修图控件 |

旅程记录：`real-journeys.json`。照片不在本次旅程中实际上传/导出，完整修图/正式交付流程未重新验收，不将本轮阶段工具检查写成全摄影闭环通过。

测试准备通过现有API建立合成身份、公司和预约；摄影师/staff激活仅在独立测试数据库种入，未宣称这一步经过管理员UI。没有使用现有生产管理员替代普通B身份。服务器业务、真实客户和两个原生项目未修改。

## 7. 截图与证据

目录：`docs/ux/evidence/pro-workspace/`。

- **46张唯一实施后截图**：39张合成契约数据、7张隔离真实API页面。数据模式、宽度、路径分别在 `browser-manifest.json` 和 `validation.json` 标记。
- 核心三页覆盖1440/1280/390 × light/dark共18组；其他截图覆盖单条、100条、空、加载、错误、待审/拒绝/暂停/停用/历史、不同角色。
- 所有记录尺寸检查无横向溢出；实际查看了桌面/窄屏、表单、单条列表及真实订单结果的代表图。
- 最终新标签页干净启动：`fresh-console.json` 中错误为0。开发期间临时缺CSS时的2条Vite HMR错误另行记录，不当作最终页面错误。
- 旧截图是上一轮实际浏览器/合成响应留证，复制到before并记录日期/来源；不是本日重新抓拍。企业状态旧截图早于R1少量提示文案修正，仅作结构对照，不能说与11月6日源码逐像素一致。

| 内容 | 实施前 | 最终实施后 |
|---|---|---|
| 工作台1440浅色 | [之前](evidence/pro-workspace/before/dashboard-1440-light.png) | [之后](evidence/pro-workspace/after/dashboard-1440-light.png) |
| 订单1440浅色 | [之前](evidence/pro-workspace/before/orders-1440-light.png) | [之后](evidence/pro-workspace/after/orders-1440-light.png) |
| 订单390浅色 | [之前](evidence/pro-workspace/before/orders-390-light.png) | [之后](evidence/pro-workspace/after/orders-390-light.png) |
| 企业申请 | [旧结构](evidence/pro-workspace/before/company-unaffiliated-1440-light.png) | [创建资料1280浅色](evidence/pro-workspace/after/company-create-1280-light-top.png) |
| 单条订单 | — | [1440深色](evidence/pro-workspace/after/orders-single-1440-dark.png)、[390浅色](evidence/pro-workspace/after/orders-single-390-light.png) |
| 权威订单结果 | — | [Booking3→Order2](evidence/pro-workspace/after/real-booking3-order2-1280-dark.png) |

原生键盘与搜索回程、一次截图失败后重新捕获、角色样本等均按实际发生记录，不用概念稿或生成式图片代替界面。

## 8. 文件与测试

本轮10个既有前端文件修改，4个前端文件新增；完整SHA和边界检查在 `validation.json`。原有大量Git未提交成果保留，没有reset/clean/commit/push。

| 文件 | 实际变更 |
|---|---|
| `frontend/src/components/Layout.tsx` | 工作区宽度、移除装饰页脚、申请/历史直接导航 |
| `frontend/src/components/workspace/pro-workspace.css`（新增） | 页面、结构化订单、入驻引导、Dashboard主次栏和响应式规则 |
| `frontend/src/pages/photographer/DashboardPage.tsx` | 主动/继续/等待分层，单次订单错误 |
| `frontend/src/pages/photographer/OrdersPage.tsx` | 固定字段、搜索排序、稳定行、移除封面N+1请求 |
| `frontend/src/utils/orderList.ts`（新增） | 授权响应内组合筛选、无副作用排序 |
| `frontend/src/pages/business/CompanyStatusPage.tsx` | 多状态主体、唯一当前动作、提交结果核实 |
| `frontend/src/components/business/CompanyChoiceFields.tsx` | 可选guided外观；注册页默认行为保留 |
| `frontend/src/utils/businessNavigation.ts` | 搜索/排序的安全站内回程 |
| `frontend/src/pages/photographer/UploadPage.tsx` | 当前状态用真实状态词，不再用错误的泛化映射 |
| 既有 `DashboardPage.test.tsx`、`OrdersPage.test.tsx`、`businessNavigation.test.ts` | 适配已批准的结构变化并增加搜索回程/无媒体请求断言 |
| 新增 `CompanyStatusPage.test.tsx`、`orderList.test.ts` | 9项多状态/提交安全与3项筛选排序契约 |

实际执行：

- 定向Vitest：**16文件、242 passed、0 failed，32.58秒**，完整输出 `final-tests.log`。覆盖Layout、三页、路由/角色、session、唯一确认、Booking→Order、安全回程、任务/列表helper、登录注册、编辑器页面。
- TypeScript：使用frontend本地TypeScript检查通过；最终 `npm run build` 的 `tsc -b` 再次通过。
- Build：`npm run build` 通过，日志 `build.log`。
- Lint：现有 `npm run lint`=**oxlint**，退出0；4条既有警告（DarkroomVideoBackground两条、ParticlePortrait一条、AssetGrid一条），日志 `lint.log`。没有声称执行不存在的ESLint配置。
- 初次旧页面断言8项失败，原因是异步分组改为数据到达后出现、错误块收敛为一个、排序稳定后首批ID改变；修正断言后定向28项和最终242项均实际通过。没有删除权限或确认安全断言。
- 本轮后端代码/迁移/部署目录指纹保持一致，未重复运行S1或改数据库结构；没有把先前35项后端回归冒作本轮新执行。

## 9. 仍未完成与运行说明

1. 公网发布及真实客户验收未执行；旧短信试点窗口和服务器认证条件没有续开。5188可直接打开，但能否以某个真实身份登录仍取决于原有后端策略。
2. 订单搜索是已授权响应内的本地检索，不是全库服务端搜索；当前没有摄影师姓名、业务金额、精确照片总数或截止时间，均不展示假值。
3. 核心三页与必要反馈完成；其他影像页深层布局、正式选片到交付体验没有扩大重写，沿用原实现。
4. 成员拒绝原因没有接口字段，显示联系管理员；公司资料目前是只读概况，未伪装成完整设置。
5. 浏览器检验不是独立用户盲测；未做长期负载/内存监控、完整RAW处理或原生端联调。
6. 5194只用于查看合成界面，严禁作为真实业务服务。真实5192验收库已清理；主项目代码使用原有正式API契约，不包含测试数据分支。

本轮到此停止，不自动部署或扩展新的业务功能。
