# LensFlow 进度与下一步

更新于 2026 年 11 月 28 日 21:49（北京时间）。G1 API 与 Web 已上线。微信成片网格版已冻结，当前发布事项是完成同一基线的真机验收和送审准备。HarmonyOS 沿用当前轮次的暂停安排。

## 各端现状

| 范围 | 已完成 | 待验证或决策 |
| --- | --- | --- |
| API 与生产数据库 | 11 月 23 日切到 G1，数据库修订 `g1d5e8b2c901`。生产回执包含切换前备份、媒体清单和迁移对账。11 月 22 日演练过兼容 G1 与 LF-042–044 的 API 回退镜像。11 月 28 日公网 `/health`、`/ready` 均返回 200。 | 公网探针只覆盖当时可达性和就绪状态。11 月 25 日新增的预约日期校验已通过本地隔离回归，当前发布记录尚未包含该后端增量。 |
| Web | 11 月 23 日随 G1 上线。11 月 28 日公网首页返回 200，HTML SHA-256 与冻结发布回执一致。正式摄影师工作台仍为 `/dashboard` 的 R2。 | R3.1 留在本地 `/dev/dashboard-r3`，已做受控账号、业务入口和响应式验证。正式切换待确认。 |
| 微信 | 预约与改期共用时间意向交互，修正订单进度展示。11 月 25 日受控 iPhone 已证实旧版 JPEG 下载、系统相册保存与回读。11 月 28 日版加入双列成片网格、灯箱、逐张保存状态和一键保存，通过 225 项定向测试、类型检查、构建及 34 个模板编译。 | 最新隔离扫码包的真机回执为 `PENDING`，开发版上传和送审待推进。全量回归已补齐，见本页自主验收记录。私有媒体正向证据目前限 iOS 基础库 `3.18.1` 及所需运行时能力。ZIP、大于 16 MiB 的成片和其他设备仍需明确可执行的领取路径。 |
| HarmonyOS | H5 `0.5.0` 完成 282 项历史回归，已构建无签名调试 HAP 并在官方模拟器运行。 | H5 为部分验收。系统相册确认及回读、签名和物理机待补。恢复开发时先复核 DevEco SDK 路径和可复现构建。 |

[G1 发布回执](../../.agentwork/lensflow-release-20261122/production-g1-20261123-04/result.json) · [API 回退演练](../../.agentwork/lensflow-release-20261122/rollback-attempt-02/rollback-result.json) · [接续交接第 09、13、16 节](LENSFLOW_P0_P1_20261124.md) · [Web R3.1 收尾](LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md) · [HarmonyOS H5 交付报告](../../../LensFlow-HarmonyOS/docs/h5/12-h5-delivery-report.md)

## 微信候选与工作区

- 正式候选 `wechat-candidate` 的源码指纹为 `103c0727f04e95cf2bb3e1f2c86c692eb821b199a58dc357176c7e8ca14b1602`。隔离真机预览 `wechat-iphone-qa` 的指纹为 `0521e988deceb4e5bcb3ccbb87625b52e3737db129b72f9c60ee15d15385369c`。两份快照各 299 个运行文件逐一核验通过，正式候选的 211 个非 JS 文件与当前微信工作区一致。两包有 10 个环境和隔离相关文件差异。扫码二维码和模拟器回执的哈希与出包记录一致。[正式候选清单](../../.agentwork/lensflow-20261128-delivery-grid/wechat-candidate-manifest.json) · [隔离候选清单](../../.agentwork/lensflow-20261128-delivery-grid/wechat-iphone-qa-manifest.json) · [出包回执](../../.agentwork/lensflow-20261128-delivery-grid/preview-receipt.json)
- 真机隔离窗口已过期。21:58 通过只读 SSH 核验该次运行回执，HTTPS 规则、容器及临时数据均已回收，生产基线检查通过。旧二维码保留为出包证据。[窗口回执](../../.agentwork/lensflow-20261128-delivery-grid/remote-state.json)
- 11 月 24 日冻结对照的全量回归为 995 通过、21 项已有失败。11 月 28 日的 225 项是交付与私有媒体定向回归。自主验收补跑网格版全量对照，1,003 项通过，21 项与既有失败逐项一致。主仓 `design-system` 与微信工作树 `dev/wechat` 均含未提交改动和未跟踪文件，独立 HarmonyOS 工程仍未创建首个 Git 提交。接续以冻结清单定位改动，并在独立发布分支准备最小代码集。[全量对照](../../.agentwork/lensflow-p0-p2-20261124/wechat-regression-comparison.json) · [网格版定向日志](../../.agentwork/lensflow-20261128-delivery-grid/jest.log)

## 推进顺序

1. **P0 · 用 11 月 28 日网格版完成真机复验。** 旧隔离路径、容器和临时数据已核实回收。在下一次获准的验收窗口复用合成账号和隔离数据，准备包含多张 JPEG 的已交付订单。用 iOS 支持环境从订单进入成片页，验证缩略图真实加载、点图和滑动、返回滚动位置、一键保存和系统相册回读。补测拒绝相册权限后重试、授权到期或撤回、换号隔离与临时文件回收。记录包指纹、微信及基础库版本、各项结果和脱敏证据。窗口结束时留存回收回执。[现有接手步骤](LENSFLOW_P0_P1_20261124.md#12--iphone-验收入口与受控登录)
2. **P0 · 明确首发覆盖范围并准备送审。** 对实际支持的环境复验选片、修图和领片入口。若首发覆盖 Android 或其他基础库，补对应真机证据。有不支持的设备、ZIP 或超限文件时，在订单内验收可达的工作室联系或交付路径。沿用本页网格版全量回归及已有失败对照，候选改动后按受影响范围更新验收。确认正式候选配置指向生产，按清单核对隔离差异，上传正式候选并记录微信开发版标识。在这个开发版上侧重核对真实登录、订单入口和生产配置，然后推进送审。
3. **P1 · 收尾预约规则和选片修图。** 将后端日期校验单独准备发布，验证北京时间跨日、历史请求重放、过去日期拒绝和改期失败后原值保留。微信后续优先做大相册已选核对、修图大图入口与按张重试，确保单张反馈与整轮确认验证各自所需的预览和版本。首登录提示和预约超时恢复随后处理。[预约改动与验证](LENSFLOW_P0_P1_20261124.md#09--统一预约时间与准备受控交付订单) · [体验评估](LENSFLOW_WECHAT_UX_AUDIT_20261125.md)
4. **P2 · 恢复其他端的独立验收。** 在微信送审闭环后，安排 Web R3.1 审查。HarmonyOS 恢复排期时，从 SDK、签名和物理机相册回读接续 H5，再决定后续分发。

## 11 月 28 日自主验收

| 验收项 | 结果 |
| --- | --- |
| 微信全量编译运行时回归 | 用同一份现有测试分别对照 11 月 24 日冻结包及 11 月 28 日网格包。两轮 50 套、1,024 项，均加载 70 个冻结编译模块。网格版 1,003 通过、21 失败。失败用例与 11 月 24 日原回执的 21 项逐一相同。旧包在本次测试集另有 14 项失败，集中在后续预约、进度和交付用例。 |
| 候选完整性与编译 | 两包各 299 个文件与清单一致。正式候选的 88 个 JS 文件重编后字节完全一致。官方 WXML/WXSS 编译通过，覆盖 34 个模板。 |
| 后端交付流程 | 主仓使用隔离 SQLite 和本地临时媒体通过 50 项测试。覆盖统一订单到成片、原始字节、撤回、跨客户拒绝和交付状态。 |
| 模拟器交付 | 可沿用原先与网格版出包哈希绑定的通过回执，该回执覆盖四张合成照片、点图、翻页、滚动恢复及模拟保存。本轮新开隔离副本时，模拟器能进路由，页面应用数据未挂载。重开以及改用预编译 JS 后复跑仍停在载入，本轮独立界面复验未完成。 |
| 旧真机验收环境 | 只读状态回执为 `EXPIRED`。四项回收检查均通过，涉及 HTTPS 规则、容器、临时数据及生产状态。 |
| iPhone 真机 | 当前会话未发现可控制的 iPhone 微信。沿用旧版的系统相册写入和真实授权证据，网格版在 iOS 上的交互和系统相册回读维持待验。 |

同一正式候选的后续验收可沿用上述编译、全量回归和后端证据。真机接续聚焦本版差异，从订单打开网格，查看和切换照片，返回网格，一键保存并在 iOS「照片」中回读。当前体验包尚未送审。

[全量对照](../../.agentwork/lensflow-20261128-wechat-self-acceptance/jest-comparison.json) · [包完整性](../../.agentwork/lensflow-20261128-wechat-self-acceptance/package-integrity.json) · [编译比对](../../.agentwork/lensflow-20261128-wechat-self-acceptance/rebuild-comparison.json) · [模板编译](../../.agentwork/lensflow-20261128-wechat-self-acceptance/native-compiler.log) · [后端回归](../../.agentwork/lensflow-20261128-wechat-self-acceptance/backend-delivery.log) · [原模拟器通过回执](../../.agentwork/lensflow-20261128-delivery-grid/native-receipt.json) · [本轮模拟器回执](../../.agentwork/lensflow-20261128-wechat-self-acceptance/native-receipt.json) · [旧窗口回收](../../.agentwork/lensflow-20261128-wechat-self-acceptance/previous-stage-state.json)

## 11 月 28 日网格版真机窗口

北京时间 22:11 启动隔离验收，计划 23:41 自动关闭。沿用 11 月 28 日网格版正式候选，独立扫码包 299 个运行文件与隔离清单一致。隔离订单有三张合成 JPEG，可实际验证点图、切换和系统相册。HTTPS 已通过受控登录、订单查询、三张图片预览与原图哈希校验，生产健康及就绪探针通过，测试数据写入限独立 SQLite。iPhone 已反馈流程可用，截图确认短信输入页和灯箱 1/3、2/3，发现四处界面问题。

真机在扫码包内使用受控账号，打开已交付订单，进入「查看成片」，点开一张并切换图片，返回网格，保存一张到系统相册并回读。记录设备验收后关闭窗口并核验回收。正式候选沿用同版本的全量回归和构建记录。

[出包回执](../../.agentwork/lensflow-20261128-grid-iphone-qa/preview-receipt.json) · [独立窗口回执](../../.agentwork/lensflow-20261128-grid-iphone-qa/remote-state.json) · [HTTPS 检查](../../.agentwork/lensflow-20261128-grid-iphone-qa/https-check.json)

## 真机反馈后的界面修订

- 首版尝试以六格显示内容，用缩为 1 px 的同层数字输入接收值。随后 iPhone 反馈无法唤起键盘，见下节修订。
- 灯箱背景、文字与控制按钮使用现有浅深主题。翻页符号以边框绘制并在 44 px 圆形触控区内单独定位。灯箱保留浏览操作，保存、重试、结果反馈和临时文件操作位于网格各图下方。照片占位使打开灯箱时网格高度保持稳定。
- 新正式候选与隔离扫码包各 299 个运行文件。相对上一版各变更五个 WXML/WXSS 文件。隔离包沿用本轮三张合成照片与截止时间。类型检查、官方 34 模板编译和回归通过。全量 50 套 1,005 项通过，21 项与旧版失败逐一相同，两条新增界面检查通过。更新后的原生键盘和界面仍待 iPhone 显示确认。

[修正版出包回执](../../.agentwork/lensflow-20261128-grid-ui-fixes/preview-receipt.json) · [修正版二维码](../../.agentwork/lensflow-20261128-grid-ui-fixes/LensFlow-微信界面修正版.png) · [回归对照](../../.agentwork/lensflow-20261128-grid-ui-fixes/regression-comparison.json) · [34 个模板编译](../../.agentwork/lensflow-20261128-grid-ui-fixes/native-compiler.log)

## 验证码原生键盘修订

iPhone 复验发现缩小后的输入控件无法唤起键盘。验证码页改为通栏、56 px 高、可直接点按的原生数字输入框。输入框同时显示数字和光标，移除六格镜像、透明输入层和强制同层属性。删除、粘贴、满六位自动提交以及离页清理已经回归。新正式候选和隔离扫码包各有 299 个运行文件，相对界面修订版只变更验证码页四个文件。类型检查和 34 个模板编译通过。全量回归 1,005 项通过，21 项既有失败逐项一致。用户在 iPhone 确认通栏版能弹出键盘，随后提出通栏改动偏离原六格设计。

[键盘修订出包回执](../../.agentwork/lensflow-20261128-native-otp/preview-receipt.json) · [新版二维码](../../.agentwork/lensflow-20261128-native-otp/LensFlow-验证码键盘修正版.png) · [编译检查](../../.agentwork/lensflow-20261128-native-otp/native-compiler.log) · [回归对照](../../.agentwork/lensflow-20261128-native-otp/regression-comparison.json)

## 恢复原六格验证码

恢复六格验证码的原模板、显示逻辑、间距、浅深配色、高亮与光标。与最初候选逐字对比六格模板及布局规则一致。单个数字输入框在六格上方覆盖整排，触摸直接进入原生输入，输入字形和原生光标由同层透明样式处理。保留六位提交、粘贴、删除和离页清理。

类型检查、OTP 编译字节对照和 34 个模板编译通过。全量回归 1,005 项通过，21 项既有失败逐项一致。新扫码包各 299 个文件与清单一致，继续使用同一独立真机窗口。iPhone 截图确认六格版数字键盘弹出，输入四位后各格显示单个数字。第一格仍有绿色原生光标，第五格同时有设计光标。

[六格版二维码](../../.agentwork/lensflow-20261128-otp-six-cells/LensFlow-验证码六格版.png) · [六格版出包回执](../../.agentwork/lensflow-20261128-otp-six-cells/preview-receipt.json) · [回归对照](../../.agentwork/lensflow-20261128-otp-six-cells/regression-comparison.json)

## 单光标修订

根据 iPhone 截图补齐微信原生输入组件的透明光标配置。正式候选与上一版比较仅有验证码 WXML 的输入属性变更，六格可见区域、透明文字 CSS、输入范围和焦点逻辑沿用。34 个模板编译通过，50 套全量回归 1,005 项通过，21 项既有失败逐项一致。扫码包复核 299 个运行文件，继续使用当前隔离窗口。微信在该 iPhone 上对透明原生光标的实际显示待确认。

[单光标预览二维码](../../.agentwork/lensflow-20261128-otp-caret/LensFlow-验证码光标修正版.png) · [单光标出包回执](../../.agentwork/lensflow-20261128-otp-caret/preview-receipt.json) · [回归对照](../../.agentwork/lensflow-20261128-otp-caret/regression-comparison.json)

## 批量与长按保存成片

iPhone 反馈灯箱关闭及翻页按钮被拉宽并覆盖照片与页码。三枚原生按钮使用 mini 和显式 44 px 宽度上下限，箭头和关闭标记保持在圆形目标内。网格仅显示照片，在原页尾链接下方提供「保存所有到相册」。灯箱底部显示「长按图片可保存」，长按已加载的照片后从操作菜单保存当前原始成片。

批量先完整读出目录，再依次保存可领取的 JPEG/PNG。已保存的照片跳过，结果未知的照片提示查看相册。分页失败时无需开始保存，遇到相册拒绝、取消、授权变化或限流时停止后续操作，报告已保存与未处理数量。每张仍使用原文件授权、内容检验和系统相册调用。

本版七个运行文件变更集中在成片页和私有预览组件。TypeScript、34 个模板编译、原生脚本语法以及包完整性均通过。全量 50 套 1,008 项通过，21 项与上一版失败逐项一致。补充覆盖跨页批量、JPEG 与 PNG、拒绝与分页错误、长按目标变化。新版已生成隔离扫码包，真机按钮尺寸、长按菜单和批量相册写入待确认。

[成片保存预览](../../.agentwork/lensflow-20261128-delivery-album/LensFlow-成片保存修订版.png) · [出包回执](../../.agentwork/lensflow-20261128-delivery-album/preview-receipt.json) · [回归对照](../../.agentwork/lensflow-20261128-delivery-album/regression-comparison.json)

## 11 月 29 日成片预览续期

北京时间 16:43 确认上一窗口已自动回收。由同一批量与长按保存候选重新预览，299 个运行文件与冻结清单逐项一致，二维码解码确认票据已更新。隔离窗口重新启用至 18:13，受控登录、三张照片预览和原图下载的共 29 项 HTTPS 检查通过。真机接续使用本节的新二维码。

[11 月 29 日二维码](../../.agentwork/lensflow-20261129-delivery-album-preview-01/LensFlow-成片保存修订版-1129.png) · [出包回执](../../.agentwork/lensflow-20261129-delivery-album-preview-01/preview-receipt.json) · [HTTPS 检查](../../.agentwork/lensflow-20261129-delivery-album-preview-01/https-check.json)

## 灯箱左右切图动效

灯箱松开横向滑动手势后，当前图沿手势方向移出，下一张从反侧滑入。左右箭头共用同一过渡。动效应用于图片容器，页码、三个控件和底部提示独立布局。切图期间屏蔽重复切换，关闭、离页和身份变化后会丢弃过期切图。保留减少动态效果偏好。

类型检查通过，34 个模板编译通过。全量 50 套 1,009 项通过，21 项既有失败逐项一致。新增回归验证左右方向、重复输入以及关闭并重开时的旧动画隔离。两个候选均复核 299 个文件。本版沿用 11 月 29 日隔离订单与 18:13 自动关闭时间，真机观感待确认。

[动画版预览](../../.agentwork/lensflow-20261129-lightbox-slide/LensFlow-灯箱滑动动画版.png) · [出包回执](../../.agentwork/lensflow-20261129-lightbox-slide/preview-receipt.json) · [回归对照](../../.agentwork/lensflow-20261129-lightbox-slide/regression-comparison.json)
