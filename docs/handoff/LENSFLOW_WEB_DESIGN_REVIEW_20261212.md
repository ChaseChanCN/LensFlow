# LensFlow Web 全端设计复核

2026 年 12 月 12 日。本地 `design-system` 分支。继[企业工作台专项复核](LENSFLOW_ENTERPRISE_WORKSPACE_DESIGN_REVIEW_20261212.md)之后，继续用 `de-ai-ui` 检查 Web 生产路由。检查范围包括公开首页、登录注册、账户安全、企业入驻和审核、业务工作台及订单详情、照片处理、客户选片状态和正式交付。

## 设计问题与改动

| 发现 | 修改 |
| --- | --- |
| 窄屏首页先展示大幅主视觉，业务说明与入口排在首屏下半段。 | 窄屏先展示标题、定位与操作。主入口直达工作台，匿名访问进入登录并保留回跳目标。三张业务卡直接进入入驻、预约和订单。 |
| 登录和注册使用两套顶部布局，营销内容挤占手机首屏。 | 共用公开导航与窄幅表单，当前入口有明确选中态。手机号提示适配窄屏，主按钮与表单同宽。 |
| 账户安全有嵌套的主要内容地标，平台审核和选片页的页头、状态与操作难以扫读。 | 账户安全改用单一主地标及共用页头。平台审核复用状态筛选样式，选片页把客户状态、上限和发布数量放在同一个区块。工作区增加键盘跳转主要内容的入口。 |
| 分析页在标题和结果之间重复显示英文眉题及装饰摘要，缺失的高光和暗部比例显示为 0%。 | 直接呈现照片、四项指标、建议、风险与复核。缺失数据用短横线表示，0% 仍表示测得的零值。从分析进入修图后可按原订单上下文返回分析。 |
| 窄屏图库的筛选与快捷键占据照片上方，灯箱的 A/B 图分在两个屏幕，修图缩略条偏高。 | 窄屏图库默认收起筛选，已有筛选的链接打开时显示条件。灯箱先并排展示两张照片，操作放在其后，适应视口时支持纵向滚动。手机修图缩短缩略条和预览高度。 |
| 正式交付待操作时，挑选成品前先显示面向收片的空态。 | 待交付且有操作权限时直接显示订单状态、成品选择和本地文件入口。最终交付仍经确认对话框。 |

## 验证范围

- 本地 Edge 用隔离接口和样片加载 24 个生产页面模板。加上选片准备及已交付场景，共 26 个业务场景，每个在 320、390、1440 像素完成检查，共 78 次页面检查。另检查 `/landing` 和未知地址的两项跳转。
- 浏览器验证包括登录回跳、切换密码登录、键盘跳转主要内容、图库筛选与照片查看器、灯箱同步缩放、分析与修图回跳、交付确认入口以及平台审核状态筛选。验证码及正式交付请求未发送到线上服务。截图中的业务记录来自本地隔离样本。
- 生产构建、设计令牌与令牌对比度检查通过。前端全量 804 项中，794 项通过，10 项失败，失败项均在上一轮基线内。分析返回测试已改为验证返回订单详情，并追加了分析与修图保留上游订单列表的回跳断言。
- 本轮结果为本地候选。下方报告可定位页面、视口、错误和交互结果。

## 证据

- [首页调整前](../../.agentwork/lensflow-web-design-review-20261212/before-screens/home-390-light.png) · [首页调整后](../../.agentwork/lensflow-web-design-review-20261212/after-screens/home-390-light.png) · [登录调整后](../../.agentwork/lensflow-web-design-review-20261212/after-screens/login-390-light.png) · [注册调整后](../../.agentwork/lensflow-web-design-review-20261212/after-screens/register-390-light.png)
- [分析调整后](../../.agentwork/lensflow-web-design-review-20261212/after-screens/analysis-390-light.png) · [图库调整后](../../.agentwork/lensflow-web-design-review-20261212/after-screens/library-390-light.png) · [320 像素灯箱同步缩放](../../.agentwork/lensflow-web-design-review-20261212/after-screens/light-table-sync-320-dark.png) · [正式交付确认](../../.agentwork/lensflow-web-design-review-20261212/after-screens/delivery-confirm-390-light.png)
- [最终 Edge 报告](../../.agentwork/lensflow-web-design-review-20261212/after-results.json) · [全量 Web 测试](../../.agentwork/lensflow-web-design-review-20261212/web-tests-delivery.json)
