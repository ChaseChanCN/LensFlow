# LensFlow 微信小程序使用逻辑与可用性评估

评估日期 2026-11-20（Asia/Shanghai）。从首次访问到找到工作室、预约、登录、查看订单、选片、审阅修图和领取成片走查。结论基于当前小程序源码、加载当前编译后页面的本地合成场景，以及既有微信开发者工具截图。相册、选片和交付截图中的模拟案例仅用于观察信息布局。本轮没有使用线上账号或真机，也没有改动小程序。

## 总体判定

**首页和登录容易进入，订单后的任务和异常恢复需要优先改。** 首页明确告知预约须等工作室确认，游客能提前浏览工作室和摄影师，登录页的标题、主操作与短信入口清楚。真正需要选择、确认或领取时，页面把过多空间给了流程说明、编号和同等强调的按钮。遇到网络失败，几个页面还会丢失下一步或直接隐藏已经取得的内容。

**当前发布配置还有一项独立阻断。** 私有媒体设备准入清单为空。本地用支持所需 API 的设备替身调用当前编译代码，依然得到未通过准入。若按此配置出包，用户会遇到相册图片打不开、修图确认无法启用、正式成片无法下载。选片按钮的启用条件也没有判断对应照片是否成功显示，形成“能按选择，眼前没有照片”的状态。应保留权限和版本校验，完成实际设备准入，并给用户一个清楚的页级说明和可执行的下一步。 [当前准入实现](../../../LensFlow-Wechat/miniprogram/services/private-media-acceptance.ts:5) · [相册按钮条件](../../../LensFlow-Wechat/miniprogram/pages/customer-gallery/customer-gallery.wxml:21) · [复核记录](wechat-usability-evidence/current-page-checks.txt)

## 使用逻辑

| 优先级 | 用户会遇到什么 | 改进方向 |
| --- | --- | --- |
| 高 | **预约提交结果未知后，离开表单可能回不到原申请。** “用原请求核实结果”只在表单页。用户按指引去查订单，原申请仍锁定，重新从工作室进入又会被拦住，订单页没有恢复入口。当前源码能确认入口和拦截关系，实际 Tab 页面复用仍待真机核对。 | 给同一账户一个“继续核实原申请”入口，保留原请求标识和内容，避免让用户为脱离锁定而另开申请。 [预约恢复操作](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.wxml:35) · [工作室入口](../../../LensFlow-Wechat/miniprogram/pages/studio-detail/studio-detail.ts:25) |
| 高 | **选片最终检查很难确认选的是哪几张。** 当前只显示“照片 #编号”、服务端版本和选择 ID。用户需要往返相册或凭记忆核对，遇到多设备冲突更费力。历史模拟画面直接显示了这个问题。 | 用已选缩略图、可打开的预览和照片数量作为主体。“保存草稿”和“确认提交”按当前状态各呈现一个最需要的动作，保留最终确认。冲突时直接说“另一台设备也改过选片”。 [检查页](../../../LensFlow-Wechat/miniprogram/pages/selection-review/selection-review.wxml:6) · [冲突截图](../../../LensFlow-Wechat/docs/m6/evidence/native/compact-375-light-final/selection-conflict.png) |
| 高 | **修图反馈对象容易选错，异常时还有无提示的点击。** 页面在多张作品之后放一个按任务编号选择的下拉框。合成场景证实，重新读取后若版本列表缩短，旧索引仍保留，输入意见并点击提交没有结果。另一场景证实，取消确认弹窗也会触发清理预览。 | 在每张图上提供“查看大图”“对此图反馈”，用任务和当前版本绑定目标。刷新后校验目标，取消确认时保持仍有效的预览，继续按现有权限和会话规则清理。把“已查看”改为与行为一致的“已加载”，或引入明确的审阅动作。 [页面实现](../../../LensFlow-Wechat/miniprogram/pages/retouch-review/retouch-review.ts:13) · [预览与反馈位置](../../../LensFlow-Wechat/miniprogram/pages/retouch-review/retouch-review.wxml:6) · [合成场景](wechat-usability-evidence/current-page-checks.txt) |
| 高 | **次要请求失败会挡住已有内容。** 合成场景证实，下一页订单失败后，第一页还显示在屏幕上却无法点开。工作室资料已取到时，摄影师列表失败仍会清掉整张详情。改期错误提示还会被随后的详情刷新清空。 | 分开维护列表续页、详情核实和写入回执。订单详情现有的重新核实可以保留，改期结果保留到核对完成。工作室资料继续可见，可选摄影师失败就地重试。 [订单错误处理](../../../LensFlow-Wechat/miniprogram/pages/orders/orders.ts:27) · [工作室加载](../../../LensFlow-Wechat/miniprogram/pages/studio-detail/studio-detail.ts:15) · [改期处理](../../../LensFlow-Wechat/miniprogram/pages/service-order/service-order.ts:32) |
| 中 | **搜索条件和分页不同步。** 输入新关键词但尚未按搜索时，点“加载更多”会把新词和旧偏移量一起请求并混入旧列表。本地场景确认出现两类结果混排。 | 记录上次已提交的搜索词，或在草稿词变化后停用旧分页，直到重新搜索。 [搜索实现](../../../LensFlow-Wechat/miniprogram/pages/studios/studios.ts:13) |
| 中 | **部分成片文件没有可理解的领取结果。** 在设备准入放行后，ZIP 可进入临时目录，页面没有留存或导出途径，离开后临时文件清理。文件过大也可能到点击下载后才告知。 | 文件卡在下载前标明可预览、可保存、暂不可领取及原因。对无法在小程序留存的文件给出经过验证的交付途径。保留系统相册保存的明确状态。 [交付操作与 ZIP 文案](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.wxml:20) · [文件阈值](../../../LensFlow-Wechat/miniprogram/services/delivery-download.ts:74) |

## 易读、易用与页面层级

- **工作室与预约。** 已有截图中，“预约拍摄”“查看我的订单”“返回工作室列表”同样醒目，游客预约页的“刷新摄影师列表”也和“登录后继续”同等突出。把“预约拍摄”或“登录后继续”设为首要入口，其他操作降为次要。日期用一个选择方式即可，同时保留“日期待沟通”的空值。当前选择器从 1970 年开始，源码只校验日历合法性，建议减少误选过去日期。 [工作室开发者工具截图](../../../LensFlow-Wechat/docs/handoff/unified-order-evidence/native/light-studio-detail.png) · [预约截图](../../../LensFlow-Wechat/docs/handoff/unified-order-evidence/native/light-booking-guest.png) · [日期控件](../../../LensFlow-Wechat/miniprogram/pages/booking/booking.wxml:25)
- **订单详情。** 现有模板先显示完整服务 ID、原始时间和全部服务进度，再显示「前往选片」「审阅修图」或「领取成片」。建议首屏显示“当前状态＋谁需要做什么＋下一步”，把完整编号和历史流程放到详情，时间沿用项目已有的本地化格式。 [订单详情模板](../../../LensFlow-Wechat/miniprogram/pages/service-order/service-order.wxml:6)
- **交付。** 模拟截图中，即使略去模拟提示，文件之前仍有多段关于预览尺寸、RAW、MiB、临时副本和权限的说明。简化首屏为“正式成片已发布”和文件列表，把对应限制放到文件卡或展开说明。技术错误码留给诊断信息，用户侧说清楚原因和能做的事。 [交付截图](../../../LensFlow-Wechat/docs/m6/evidence/native/compact-375-light-final/delivery-directory.png) · [当前交付说明](../../../LensFlow-Wechat/miniprogram/pages/customer-delivery/customer-delivery.wxml:2)
- **登录与基础组件。** 最终精修截图的标题、验证码光标、输入格、重发和修改号码清楚。主按钮的“一键注册/登录”可以明确写出“微信”，让认证方式更好区分。账号冲突需要联系支持时，建议在登录失败页提供可到达的支持入口。按当前基础色与页面背景测算，普通正文对比度为浅色 12.98:1、深色 16.58:1，次要文字为 5.37:1、7.83:1。这些数值只覆盖基础文字配色。 [最新登录截图](../../../LensFlow-Wechat/docs/handoff/login-final-polish-evidence/final/login.png) · [验证码截图](../../../LensFlow-Wechat/docs/handoff/login-final-polish-evidence/final/otp.png) · [基础配色](../../../LensFlow-Wechat/miniprogram/styles/base.wxss:15)

## 改进顺序

以**能找回原申请、能核对和完成任务**为首轮验收目标。并行准备私有媒体真机证据。先修预约恢复入口、续页和改期错误回执，再把订单首屏下一步、选片缩略图和卡片内反馈做成同一批体验改进。交付页最后收拢说明和文件操作。首轮完成后，用窄屏和大字模式走查“预约结果未知”“选片跨设备冲突”“修图加载失败”“相册权限被拒”四个场景，检查用户是否能说出当前状态、下一步和失败后的恢复方法。

[本地合成场景结果](wechat-usability-evidence/current-page-checks.txt) · [复核脚本](../../.agentwork/miniapp-ux-review/check.cjs)
