# LensFlow 项目进度与下一步

2026 年 12 月 3 日，北京时间。G1 API 和 Web 已上线。微信客户领片的复审候选为已上传的开发版 `0.1.3`，已将入口改为「手机号快捷登录」，并复核了专用审核测试账号。下一步是在微信公众平台重新提交审核。等待微信审核期间，分别准备预约日期规则和 Web 修图的发布候选。

## 当前进度

| 范围 | 已确认 | 待完成 |
| --- | --- | --- |
| 生产 API 和 Web | 11 月 23 日上线 G1。本次只读复核中，首页、`/health`、`/ready` 都返回 200，首页 HTML 的 SHA-256 与 G1 发布回执一致。时隙摄影工作室的公开联系电话已可从目录和详情读取，两个接口返回一致。12 月 2 日的回执已验证号码与用户提供的内容一致。 | 预约日期规则增量待独立发布。`g1d5e8b2c901` 来自 11 月 23 日的迁移回执。 [G1 发布回执](../../.agentwork/lensflow-release-20261122/production-g1-20261123-04/result.json) · [公开联系方式回读](../../.agentwork/lensflow-20261202-wechat-release-check/production-public-contact-readback.json) |
| 微信小程序 | `0.1.2` 增加隔离审核账号。`0.1.3` 调整登录页、手机号授权前置及确认页的展示文案，微信开发者工具已确认上传。301 个运行文件中有 12 个与上一版存在差异，范围是文案及对应构建文件。34 个原生模板编译通过，50 套回归有 1,009 项通过、21 项既有失败，用例状态与 `0.1.2` 逐项一致。 | 待管理员重新提交 `0.1.3` 并记录审核回执。现有正式相册保存准入为 iOS 基础库 3.18.1，本轮按用户决定跳过新版 iPhone 复验。 [0.1.3 候选清单](../../.agentwork/lensflow-20261203-wechat-login-branding/candidate-manifest.json) · [0.1.3 回归](../../.agentwork/lensflow-20261203-wechat-login-branding/regression.log) · [0.1.3 上传回执](../../.agentwork/lensflow-20261203-wechat-login-branding/receipt.json) |
| 微信 Android 领片 | 一台 Android 平板在合成隔离包内通过六格验证码、成片网格、灯箱、长按和批量保存。相册读回的 3 张 JPEG 与交付原文件的 SHA-256 一致。 | 正式候选在该设备上走工作室联系路径。其他设备和基础库、拒绝相册权限后重试、PNG、ZIP 与超限文件仍待各自验收。 [Android 真机交接](LENSFLOW_WECHAT_ANDROID_DEVICE_QA_20261202.md) |
| Web 修图 | 本地订单工作台已支持曲线、HSL、点颜色、色彩分级、五类局部蒙版、预设、批量调色和全局辉光。Edge 实测刷新恢复，下载文件与私有成品文件的 SHA-256 一致。 | 待冻结同一批前后端代码，验收旧草稿、全尺寸出图和客户领片。24 MP 的旧压力样本记录为高级渲染阶段约 21.8 秒，需用最新候选重测。 [修图交接](LENSFLOW_WEB_PHOTO_EDITOR_20261129.md) · [辉光验收](../../.agentwork/web-photo-glow-20261130/glow-result.json) |
| Web 工作台 R3.1 | 正式入口仍为 R2。R3.1 在本地候选入口完成了受控账号、业务跳转和响应式检查。 | 待视觉确认和真实触屏验收，再决定正式入口切换。 [R3.1 验收](LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md) |
| HarmonyOS | H5 有 282 项历史回归和无签名调试 HAP 模拟器记录。Roadshow 候选有 304 项逻辑回归和原生打包证据。 | 暂缓设备发布。在可复现 SDK、调试签名和测试真机齐备后，补真实 HTTPS 登录与领片、系统相册回读。 [H5 交付](../../../LensFlow-HarmonyOS/docs/h5/12-h5-delivery-report.md) · [Roadshow 交接](../../../LensFlow-HarmonyOS/docs/handoff/ROADSHOW_HARMONY_HANDOFF.md) |

展板和易拉宝已有展示产物，软著已有 V1.0 程序和文档鉴别材料及填表稿，公司筹备目录中有章程和组织资料。提交状态以对应系统的回执为准。 [软著材料](../../output/pdf/LensFlow软著申报/) · [公司筹备](../../申报材料/公司筹备/)

## 微信审核接续

- 12 月 3 日 23:49，微信开发者工具确认开发版 `0.1.3` 上传成功，包大小为 691,020 字节。根据登录页审核反馈，主按钮现为「手机号快捷登录」，账户帮助改为「联系客服」。手机号授权、账户与隐私说明、注册或关联确认和异常提示已同步调整。复核登录及确认页未引用平台 Logo。整改同步进入独立微信源码工作区。 [0.1.3 上传回执](../../.agentwork/lensflow-20261203-wechat-login-branding/receipt.json) · [0.1.2 上传回执](../../.agentwork/lensflow-20261203-wechat-review-account/receipt.json)
- 审核测试手机号尾号 `3412`，完整手机号与固定验证码由用户提供。点击「获取验证码」创建登录请求后直接输入固定验证码。固定验证码仅用于隔离测试身份，流程不发送真实短信。通过「我的订单 → 已交付订单 → 查看成片」可读取 3 张合成 JPEG。用编译后的微信客户端发起的真实 HTTPS 请求已覆盖登录、订单、工作室、媒体下载和退出。另核对了错误验证码、已消费请求重放、其他手机号和隔离会话访问生产账号接口均被拒绝。隔离入口预定于 **12 月 10 日 18:42（北京时间）**自动回收。 [HTTPS 各项回执](../../.agentwork/lensflow-20261203-wechat-review-account/https-check.json) · [客户端流程回执](../../.agentwork/lensflow-20261203-wechat-review-account/client-smoke.json) · [隔离环境状态](../../.agentwork/lensflow-20261203-wechat-review-account/remote-state.json)
- `0.1.3` 已重新实测固定码登录、查看隔离订单、领取合成 JPEG 和退出。浏览器安全策略仍拦截后台访问，待管理员进入「版本管理 → 开发版本」重新提交 `0.1.3`，沿用测试手机号和固定验证码。审核说明可增加「登录入口已调整为『手机号快捷登录』，授权前置和确认页的相关提示已同步调整。审核人员可使用短信验证码登录进入测试订单。」 [0.1.3 客户端流程回执](../../.agentwork/lensflow-20261203-wechat-login-branding/client-smoke.json) · [微信公众平台](https://mp.weixin.qq.com/)

## 推进顺序

1. **P0 微信客户领片复审。** 已上传登录界面整改版 `0.1.3`。从「微信审核接续」重新提交审核并记录回执。若后续要把 Android 加入正式保存范围，按实测设备和基础库单独确定范围，并给新候选补齐对应回归。
2. **P1 预约日期规则独立发布。** 从主仓提取现有后端增量，复验北京时间跨日、拒绝新建过去日期、历史幂等请求原样返回、改期失败保留原值。12 月 2 日隔离复跑的 3 项流程测试已通过。验收通过后用独立版本上线，并通过受控流程复核。 [预约规则交接](LENSFLOW_P0_P1_20261124.md#09--统一预约时间与准备受控交付订单) · [隔离复跑](../../.agentwork/lensflow-20261202-wechat-release-check/booking-regression.log)
3. **P1 Web 修图集成验收。** 以同一候选走通订单原图打开、v1/v2/v3 草稿读取、编辑、失败重试、全尺寸导出、保存私有成品和客户领片。记录 24 MP 样本的预览与导出时间，复核原图完整性及历史图像鉴权用例。发布时先准备支持扩展 v3 的 API，再切换前端，并留有能读取已保存 v3 草稿的回退版本。候选验收后恢复能力迭代，先做透视校正，再做手工修复或仿制。 [修图实现与发布顺序](LENSFLOW_WEB_PHOTO_EDITOR_20261129.md#实现与接手)
4. **P2 体验与设备分支。** 微信送审后接续大相册已选核对、修图大图入口和单张重试。R3.1 单独安排视觉和触屏验收。HarmonyOS 在设备条件齐备时恢复，先建立原生工程的源码基线，再走签名构建到真机领片。 [微信体验评估](LENSFLOW_WECHAT_UX_AUDIT_20261125.md) · [HarmonyOS 设备联调](../../../LensFlow-HarmonyOS/docs/handoff/HARMONYOS_M2_R1_DEVICE.md)

## 代码与发布基线

主仓 `design-system` 本地与远端均为 `02eeb17`。独立微信仓 `dev/wechat` 本地为 `b878566`，远端为 `6570447`。两个工作树都含大量本地改动与未跟踪文件，按候选清单提取所需文件并在独立发布分支记录版本、构建产物指纹、验收回执及回退目标。`LensFlow-Harmony` 对应远端 `dev/harmony`，原生工程所在的独立 `LensFlow-HarmonyOS` 当前还没有首个提交。 [GitHub 分支](https://github.com/ChaseChanCN/LensFlow/branches)
