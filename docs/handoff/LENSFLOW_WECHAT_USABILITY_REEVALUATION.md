# LensFlow 微信小程序可用性复评

2026-11-21（Asia/Shanghai）。复评对象为第一轮改造写回后的 `LensFlow-Wechat` 本地仓库。第一轮的 44 个文件均与写回记录相符。本次只读核查了业务代码，使用当前运行时 JavaScript、断网合成场景和编译后的 WXML 页面结构检验用户操作路径。页面结构证据可核对显示顺序、文案和按钮条件。窄屏、系统大字模式、真机私有媒体和正式交付仍待实测。 [第一轮报告](LENSFLOW_WECHAT_USABILITY_FIRST_ROUND.md) · [版本核对](wechat-usability-reevaluation-evidence/source-check.json)

## 第一轮效果

- **找回预约更直接。** 已登录且有待核实申请时，「我的订单」直接展示「继续核实原申请」。工作室列表按已提交关键词分页的回归仍通过。
- **订单详情更容易找到下一步。** 模拟待确认修图的订单，模板依次显示「审阅并确认修图作品」「查看客户相册」和「服务进度」，服务编号在后面。订单续页失败和改期回执保留的回归仍通过。
- **选片操作更清楚。** 有未保存修改时显示「保存选片草稿」，已保存且可提交时显示「核对并提交选片」。可用设备上，目录内已选图片有缩略图和预览入口。修图暂无法安全预览时有页级说明，确认按钮隐藏。 [当前模板检查](wechat-usability-reevaluation-evidence/template-checks.json) · [回归日志](wechat-usability-reevaluation-evidence/jest-js.txt)

## 优先修复

| 优先级 | 用户遇到的情况 | 下一轮验收条件 |
| --- | --- | --- |
| 高 · 预约内容 | 点击提交后，等待核实工作室期间仍可改表单。用当前 JS 复现了弹窗显示「人像」、实际提交「全家福」。 [预约提交逻辑](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.ts#L142) | 复核、弹窗和实际提交使用同一份待确认内容。用户修改后，必须重新确认修改后的内容。 |
| 高 · 选片核对 | 相册加载 40 张后返回，目录刷新只留下首 20 张。已选的第 23 张只显示编号，仍可进入最终确认。 [相册刷新](../../../LensFlow-Wechat/miniprogram/services/gallery-controller.ts#L36) · [已选照片](../../../LensFlow-Wechat/miniprogram/pages/selection-review/selection-review.ts#L44) | 检查页能找回已授权的已选照片。仍有照片无法核对时，明确显示张数和恢复动作，最终确认前说明影响。 |
| 高 · 交付状态 | 网络异常导致重新核实失败，页面提示「不会生成下载文件」，旧文件卡仍显示可预览和下载。合成测试核对了页面与按钮状态。 [交付核实](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.ts#L19) | 核实中、核实失败和已核实时，页面提示、按钮可用性和点击处理保持一致。 |
| 高 · 领取 ZIP | 在允许下载的合成场景中，ZIP 完成下载后只能清理临时文件，离开页面副本被删除。 [文件操作](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.wxml#L23) · [离页清理](../../../LensFlow-Wechat/miniprogram/services/delivery-download.ts#L109) | 下载前标出实际可保留的领取方式。只在经过验证的可交付路径上提供领取入口。 |
| 中高 · 图库恢复 | 单图首次可看。模拟小程序退到后台再回来，即使点「重新核实预览」也恢复不了。另一个场景中，选片核实途中会话变化，页面一直显示「正在核实」。 [单图恢复](../../../LensFlow-Wechat/miniprogram/pages/photo-viewer/photo-viewer.ts#L12) · [选片核实](../../../LensFlow-Wechat/miniprogram/pages/selection-review/selection-review.ts#L23) | 返回前台能重新核实同一照片。登录失效时结束等待并给出登录恢复或返回入口。 |
| 中 · 修图意见 | 已经写了意见仍可确认整轮结果，弹窗没有交代草稿会被清除。另从接口实现确认，提交一张图的意见会将**整轮**切回修图。 [确认弹窗](../../../LensFlow-Wechat/miniprogram/pages/retouch-review/retouch-review.ts#L159) · [反馈后的状态](../../../LensFlow-Wechat/backend/app/api/v1/customer_retouch.py#L117) | 确认整轮前交代未提交意见如何处理。提交某张意见前说明工作室将重新处理本轮。 |

**发布验收仍有独立阻断。** 当前设备准入名单为空。依赖私有媒体的相册、修图预览与正式下载仍需获批准的平台和基础库版本。交付卡的预览按钮还未随该状态禁用。下一轮可先处理界面反馈，真机放行须用实际设备证据验证。 [设备准入配置](../../../LensFlow-Wechat/miniprogram/services/private-media-acceptance.ts#L5) · [交付预览条件](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.wxml#L22)

## 阅读和操作层级

- **交付页最需要简化。** 可用状态下，标题之后还有三段说明和一个刷新操作，用户才看到首个文件名。文件类型、保存目的地、是否超限应直接出现在卡片上。用 16 MiB 加 1 字节的合成文件复测时，卡片仍显示可下载，点击后才提示超限。另有一张照片正在保存到系统相册时，第二张的保存按钮仍可点击，但无反馈。两种情况都应在操作前说清原因。 [编译后的内容顺序](wechat-usability-reevaluation-evidence/template-checks.json) · [交付合成场景](wechat-usability-reevaluation-evidence/delivery.txt)
- **把按钮名称与落点对齐。** 列表上的「前往选片」实际只是打开订单详情。建议列表显示「查看订单」和独立的「待选片」状态，具体任务入口留在详情中。 [列表路由](../../../LensFlow-Wechat/miniprogram/pages/orders/orders.ts#L80) · [卡片文案](../../../LensFlow-Wechat/miniprogram/services/service-orders.ts#L48)
- **减少预约步骤里的重复操作。** 新预约同时有手输日期和选择器，实测过去日期可通过表单校验。改期页缺少清除已有意向日期或时间的入口。原申请恢复页的记录核对动作位于锁定表单下方，读取首批后只给提示。建议保留一个日期入口与「待沟通」选项，并把原申请核对动作放在页首。 [预约模板](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.wxml#L28) · [改期模板](../../../LensFlow-Wechat/miniprogram/pages/service-order/service-order.wxml#L23)
- **保留首页主入口，统一它后面的用语。** 首页「预约一次拍摄」容易理解，确认主体可与预约、订单页统一为「工作室」。登录主按钮可写明使用微信，账号需核验时提供可到达的支持入口。修图卡目前是固定高度的预览框，大图审阅仍缺可操作入口。 [首页](../../../LensFlow-Wechat/miniprogram/pages/home/home.wxml#L8) · [登录](../../../LensFlow-Wechat/miniprogram/pages/login/login.wxml#L4) · [修图预览样式](../../../LensFlow-Wechat/miniprogram/components/lf-private-image/lf-private-image.wxss#L2)

## 复评证据与推进顺序

- JavaScript 优先复跑 18 个定向套件，401 项通过、1 项失败。失败用例直接期待合成交付文件，按仓库默认配置执行时取到空列表。该测试、交付运行时代码和环境配置与第一轮改造前基线一致。在单独测试进程显式加载合成仓储后，该用例通过。 [回归日志](wechat-usability-reevaluation-evidence/jest-js.txt) · [基线核对](wechat-usability-reevaluation-evidence/source-check.json) · [合成仓储复测](wechat-usability-reevaluation-evidence/delivery-fixture-recheck.txt)
- 11 个离线合成场景覆盖预约与订单、图库与修图、交付。另用本地 `wcc` 编译当前页面模板，检查 5 页的内容与按钮顺序。 [预约与订单](wechat-usability-reevaluation-evidence/booking-orders.txt) · [图库与修图](wechat-usability-reevaluation-evidence/gallery-selection-retouch.txt) · [交付](wechat-usability-reevaluation-evidence/delivery.txt) · [模板输出](wechat-usability-reevaluation-evidence/template-checks.json)
- 第二轮先修复确认内容一致性、选片核对与会话恢复、交付按钮和状态。随后改交付文件卡与修图确认说明，最后统一入口文案和日期操作。验收时用窄屏与系统大字模式走查「确认原申请」「找回后页已选照片」「交付无法核实」三条路径，观察用户能否找到下一步。
