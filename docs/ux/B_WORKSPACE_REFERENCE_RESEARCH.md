# B端专业工作区参考研究

2026-11-06。限定研究：公开官方资料与其展示的产品截图；没有登录或注册竞品账户。账户内实际交互未验证，不把公开帮助说明写成亲测。

| 产品与官方依据 | 可核验模式 | 采用 | 不采用 |
|---|---|---|---|
| [Linear My Issues](https://linear.app/docs/my-issues)及页面截图 | 本人关联任务、分组与优先级、部分分组仅在适用时出现 | 任务有身份范围；行动与等待不同层级；空的次级组不占主区域 | 未有依据的SLA/紧急度、复制其品牌和大量开发项目导航 |
| [Shopify订单视图](https://help.shopify.com/en/manual/fulfillment/managing-orders/viewing-orders/searching-orders) | 稳定订单列、状态视图、搜索与筛选、列表到详情 | 即使只有一条也保留字段表头；搜索/阶段/排序保留URL及回程 | 金额、退款和收款列，LensFlow没有这些接口 |
| [Stripe Dashboard](https://docs.stripe.com/dashboard/basics) | 主导航按业务对象；首页包含需要处理的通知；支持搜索与键盘操作 | 紧凑工作上下文、对象列表、明确主要操作 | 经营趋势、支付概览和可定制图表，不属于当前数据能力 |
| [Asana My Tasks](https://help.asana.com/s/article/my-tasks) | 本人任务、分区/不同任务视图 | 本人工作与公司观察区分离 | 自定义任务系统、虚构截止日期。帮助页面外壳报告CSS Error，账户内布局未验证 |
| [Pixieset项目](https://help.pixieset.com/hc/en-us/articles/24724197072397-Using-projects-to-organize-your-client-work)及官方项目图 | 把会话、图库、资料放在同一项目，状态便于快速扫描 | 订单作为影像工作的唯一上下文 | 拖动改阶段、额外合同/发票模块，当前状态机不支持 |
| [HoneyBook Pipeline](https://help.honeybook.com/en/articles/2463528-customize-your-pipeline-in-honeybook) | 按真实阶段组织项目及列表视图 | 阶段与下一步在同一行对应，保持筛选上下文 | 新增自定义阶段/自动推进，无后端契约支持 |
| [Studio Ninja Workflows](https://help.studioninja.co/en/articles/427145-workflows) | 工作任务受业务阶段约束 | 仅在状态/权限允许时提供当前操作 | 复制自动邮件、日程与费用能力 |

官方截图资源：Linear文档的My Issues图、Pixieset文档的Projects2.1图已通过官方链接打开。其余产品仅核验公开文档描述/公开素材，没有完整登录交互证据。未研究Notion/ClickUp账户内布局，不作具体断言。

最终结构：继续采用三个业务组的紧凑顶部导航。当前企业只有6个二级入口；侧栏会持续占用照片/编辑画布宽度，而不会增加业务意义。页面使用按任务匹配的宽度：订单宽列表，工作台行动主栏+低权重观察栏，入驻适中宽度的分步主体。账户/企业信息位于稳定顶部，摄影工具保留订单内部。

研究成果用于确定交互模式，不复制竞品配色。没有接入新的KPI、统计API或商业模块。
