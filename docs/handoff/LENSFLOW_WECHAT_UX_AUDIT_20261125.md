# LensFlow 微信小程序设计与使用逻辑评估

评估日期 2026-11-25（北京时间）。本地微信工作树的 297 个运行文件与最新「改期选项版」扫码候选逐项一致。检查覆盖客户发现工作室、登录、预约、订单、选片、修图和领取。以候选源码、微信开发者工具渲染、隔离测试和已有真机回执为依据。正式候选尚待 iPhone 订单页验收，已有 iPhone 证据覆盖旧候选的订单列表与详情，以及独立受控订单的授权、下载和相册回读。[版本核验](../../.agentwork/lensflow-wechat-ux-audit-20261125/baseline.json) · [真机范围](LENSFLOW_P0_P1_20261124.md)

## 设计判断

- **新版订单详情可作为后续页面的参考。** 首屏先回答订单现在到哪一步，有可用操作时紧接选片、修图或领片。拍摄信息分成标签和值，工作室入口独立，编号和提交时间后置。新版改期两种状态互斥，日期和时间只在需要时展开，取消可恢复原摘要。对未确认订单，这种页面层级清楚。[订单页渲染](../../.agentwork/lensflow-wechat-ux-audit-20261125/order-time-only.png) · [改期模拟器验证](../../.agentwork/lensflow-p0-p2-20261124/service-order-schedule-choice-01/native-choice-result.json)
- **首页适合第一次进入，回访任务的引导还有空间。** 暖灰底、深色文字和较大的字级形成稳定风格，首屏能看到预约入口及工作室确认提示。品牌名、主文案和流程介绍占用较多空间。回访时从底部「订单」能继续，首页本身没有按进行中的订单引导下一步。后续可以把首访介绍和回访继续处理区分开。[首页渲染](../../.agentwork/lensflow-wechat-ux-audit-20261125/home.png)
- **预约和照片任务页的操作层级弱于订单详情。** 新预约的可选项、清空按钮和主按钮消耗同量级的垂直空间。相册首屏先出现状态、检查与刷新，再到照片，单张卡片还有选择和预览按钮。视觉优化应优先让表单必填项、照片和阶段任务占据注意力。保留可读的错误、冲突和授权提示。[预约渲染](../../.agentwork/lensflow-wechat-ux-audit-20261125/booking-current-time-controls.png) · [相册模板](../../../LensFlow-Wechat/miniprogram/pages/customer-gallery/customer-gallery.wxml)

## 使用逻辑

| 优先级 | 当前问题与用户影响 | 建议验收标准 |
| --- | --- | --- |
| **P0 · 私有照片与成片领取** | 私有媒体客户端准入仅覆盖 `iOS / 3.18.1` 且仍检查相应微信能力。订单可能显示「审阅」或「领取」，进入后当前设备只能读提示或文件名。ZIP 或超过 16 MiB 的文件在已准入环境也没有可保留的默认领取方式。现有提示要求联系工作室，任务页没有对应直达入口。 | 用同一正式候选，在每个首发支持的设备覆盖选片、修图预览、JPEG 下载和相册回读。对暂不支持的设备和文件提供可实际使用的订单内联系方式或交付方式，保留媒体授权约束。 [准入判断](../../../LensFlow-Wechat/miniprogram/services/private-media-acceptance.ts) · [交付入口与提示](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.wxml) · [格式限制](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.ts) |
| **P1 · 新建与改期的时间模型** | 新建预约填日期和时间后出现两个「改为待沟通」，和订单详情的二选一交互不一致。新建日期控件有最早日期，改期没有，模拟器可把过去日期写进草稿，编译后的仓储也会将它交到 HTTP 边界。后端本地源码接受格式合法的日期，未见这一入口核对过去日期。仅有时刻的摘要只显示 `15:00`。 | 两处共用一套意向交互和日期规则，允许业务认可的部分填写。已加载历史日期的展示与新提交规则明确区分。仅有时刻时把日期仍待沟通写清楚。 [新预约控件](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.wxml) · [改期模拟器](../../.agentwork/lensflow-wechat-ux-audit-20261125/modify-past-date.png) · [本地 HTTP 边界](../../.agentwork/lensflow-wechat-ux-audit-20261125/schedule-repository-mock.json) · [后端改期处理](../../backend/app/api/v1/customer_services.py) |
| **P1 · 进度语义** | 模拟待修图确认订单，顶部写「等待修图确认」，四段进度却高亮「选片」。整理照片也归到「拍摄」组。用户需要展开才能确定光标代表组还是实际阶段。 | 可保持四段布局，当前段使用准确阶段文字或明确的合并名称。首屏文字、主操作和展开后的阶段在同一笔订单上对得上。 [状态渲染](../../.agentwork/lensflow-wechat-ux-audit-20261125/order-review-progress.png) · [分组实现](../../../LensFlow-Wechat/miniprogram/pages/service-order/service-order.ts) |
| **P1 · 选片核对与修图反馈** | 选片核对可能需要点「继续查找已选照片」，在目录中分批找回已选片，再保存和确认。修图逐张意见和整轮确认复用全批预览已加载条件。某张作品的预览失败，会同时拦截已成功看过的其他作品的反馈。修图只有卡片内预览，适合看整体，细节审阅入口尚缺。 | 大相册核对时能直接看到已选片及加载失败项。把逐张意见与整轮确认的核对条件分清，保留授权及版本校验。失败提示给出重试目标。 [核对选片](../../../LensFlow-Wechat/miniprogram/pages/selection-review/selection-review.wxml) · [修图决策条件](../../../LensFlow-Wechat/miniprogram/services/retouch-runtime.ts) · [意见处理](../../../LensFlow-Wechat/miniprogram/pages/retouch-review/retouch-review.ts) |
| **P2 · 首次登录和超时恢复** | 需要手机号授权时主按钮继续叫「微信登录或注册」，用户很难从按钮判断下一步。预约结果未知时，需要读首批、跳订单列表、返回、勾选确认，才可用原请求核实，安全但步骤多。 | 明确区分身份检查、手机号授权与账户确认。超时页突出一个核实原申请的动作，复用同一请求标识，核实结果就地展示并防止重复预约。 [登录页面](../../../LensFlow-Wechat/miniprogram/pages/login/login.wxml) · [预约恢复](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.wxml) |

## 下一轮执行顺序

1. 先做成片交付的设备矩阵和可执行降级。用正式候选和受控已交付订单验收，至少覆盖一个支持环境的完整领取和一个暂不支持环境的有效去向。若首发需要 Android，单独留同一候选的设备证据。
2. 将新预约和改期时间区统一为一个交互方案。复验完全待沟通、仅日期、仅时刻、两项齐全、改期失败和旧值回读。与此并行修正订单进度文案映射。
3. 优先缩短多照片核对和修图反馈动作，再处理首登、首页任务入口和预约找回。以客户能独立从预约走到相册回读作为整体验收。

## 验证范围与接手

- 本次没有改动产品源码，也未触发预约、取消、改期或交付业务提交。首轮模拟器用合成页面数据，环境隔离只覆盖编译后的 JS，开发者工具还会编译 TypeScript。后续副本的两份环境文件均改到本机回环，已核实运行时地址，跨页面自动化复跑在模拟器页面节点定位处停止。线上验收状态采用已有证据。
- 本地证据和脚本在 `.agentwork/lensflow-wechat-ux-audit-20261125/`。日期和进度的展示问题在首轮合成页面复现，日期提交边界有独立的无网络仓储测试。交付可用性以源码与历史真机回执判断，合成文件卡只用于观察布局，登录及修图结论为源码审查。[综合页面检查](../../.agentwork/lensflow-wechat-ux-audit-20261125/native-audit.json) · [回环复跑日志](../../.agentwork/lensflow-wechat-ux-audit-20261125/native-audit-product-loopback-final.log)
