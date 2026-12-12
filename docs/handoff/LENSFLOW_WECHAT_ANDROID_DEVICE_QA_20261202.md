# LensFlow 微信 Android 真机验收

2026 年 12 月 2 日，北京时间。本轮验收了用户已连接的 Android 平板。ADB 设备标识为 iPA2691，微信运行时报告机型 PA2473、微信 8.0.80、基础库 3.18.2。微信开发者工具通过项目路径执行自动预览。收到避免打断电脑操作的要求后，平板操作、截图和系统相册回读均通过后台 ADB 完成。

## 11 月 29 日冻结版

- 原隔离版 299 个运行文件在预览后仍与冻结清单逐项一致。通过合成账号完成六格验证码输入。收起原生数字键盘后点第五格，键盘重新唤起，画面仅显示一个光标。输入完整验证码后自动登录，订单列表返回一笔合成已交付订单。 [六格键盘](../../.agentwork/lensflow-20261202-android-device-qa/android-otp-keyboard.png)
- 从订单打开成片目录，看到 3 张 JPEG 的名称和大小。当前正式候选的私有传输配置只放行 iOS 3.18.1，因此 Android 显示领取兜底。页面可以返回订单并进入「查看工作室」，合成工作室页未配置公开电话。订单内的「联系方式」来自预约资料。可达性已验证，实际联系与交付仍需有公开联系方式或已确认的渠道。 [成片兜底](../../.agentwork/lensflow-20261202-android-device-qa/android-delivery-fallback.png) · [工作室页](../../.agentwork/lensflow-20261202-android-device-qa/android-studio.png)
- 订单原文提示「可保存到手机相册」，与当前设备可用功能不一致。已将两个模板改成提示查看领取方式，并指明订单详情里的工作室入口和原预约渠道。以 11 月 29 日正式候选为基线复核，更新后的本地候选 299 个运行文件中只变更这两个 WXML。TypeScript 检查、34 个模板原生编译和 86 项交付及设备准入定向用例通过。 [文案候选文件清单](../../.agentwork/lensflow-20261202-android-device-qa/wechat-candidate-copy-fix-manifest.json)

## Android 3.18.2 隔离正向验收

| 项目 | 结果 |
| --- | --- |
| 私有传输能力 | 用同源 HTTPS 合成图片检查。Android 收到 5,397 字节分块和响应头，成功回调本身未携带正文，组装后的 JPEG 完整。手动重定向返回 302，服务端未观测到跟随请求或额外查询参数，独立接收端对照请求确实到达。 [设备传输结果](../../.agentwork/lensflow-20261202-android-device-qa/wire/android-chunk-result.png) · [服务端回执](../../.agentwork/lensflow-20261202-android-device-qa/wire/stage-result.json) |
| 隔离包范围 | 复制冻结隔离版，仅在隔离副本的 TS 和编译 JS 中加入 Android 3.18.2 测试档案。合成应用与现有正式候选使用相同的业务逻辑。 [隔离包差异](../../.agentwork/lensflow-20261202-android-device-qa/android-delivery-preview-diff.json) |
| 网格与灯箱 | 三张真实 JPEG 缩略图全部加载。验证左滑、右滑、箭头、页码和关闭回网格。录屏逐帧确认两个方向的滑入位移。预览过期后，从网格再次点开第三张可重新加载。 [网格](../../.agentwork/lensflow-20261202-android-device-qa/android-profile-grid.png) · [双向手势录像](../../.agentwork/lensflow-20261202-android-device-qa/android-lightbox-gestures.mp4) · [过期后重开](../../.agentwork/lensflow-20261202-android-device-qa/android-preview-after-expiry.png) |
| 长按与批量保存 | 灯箱长按第二张后保存；页尾批量补存其余 2 张并跳过已保存的 1 张。Android 系统相册 MediaStore 中找到并读回 3 张 JPEG，逐张解码成功，尺寸、字节数和 SHA-256 与受控交付原文件一致。 [长按保存](../../.agentwork/lensflow-20261202-android-device-qa/android-longpress-save-result.png) · [批量结果](../../.agentwork/lensflow-20261202-android-device-qa/android-batch-save-result.png) · [相册回读](../../.agentwork/lensflow-20261202-android-device-qa/android-system-album-readback.json) |
| 环境回收 | HTTPS 隔离回归 29 项验证通过。传输探针和订单隔离入口均主动关闭，核验 HTTPS 路由、容器、临时数据和生产探针。生产数据库写入为 0。 [HTTPS 回归](../../.agentwork/lensflow-20261202-android-device-qa/https-check.json) · [订单环境回收](../../.agentwork/lensflow-20261202-android-device-qa/remote-state.json) |

Android 3.18.2 在本设备上通过隔离领取正向验收。该设备本次未出现相册授权请求，拒绝后重试仍待真机验证。其他 Android 设备、其他基础库、PNG、ZIP、超限文件和新版 iPhone 回归仍待各自验收。正式候选当前仍沿用现有设备范围，开发版上传和送审待推进。如首发加入 Android，先确定精确支持范围并把该设备回执绑定到新增候选，再对该候选复验。

3 张合成测试 JPEG 保留在平板微信相册目录，便于事后核对。

## 微信送审候选本地复核

使用相同的 50 套测试，分别以 JS 优先加载 11 月 29 日冻结正式包与 12 月 2 日文案候选。两轮各 1,009 项通过、21 项既有失败，用例状态逐项一致。候选的 299 个运行文件与清单逐项吻合，34 个原生模板编译通过。生产配置使用 LensFlow 公网 API，启用域名校验，私有媒体配置涵盖 iOS 3.18.1。 [全量对照](../../.agentwork/lensflow-20261202-wechat-release-check/comparison.json) · [候选原生编译](../../.agentwork/lensflow-20261202-wechat-release-check/candidate/native-compiler.json)

用户决定本轮跳过新版 iPhone 领取和相册回读复验。12 月 2 日只读核对生产工作室公开列表和详情，公开目录有 1 家工作室，详情未配置公开电话。替代领取仍需要可用的工作室联系信息或已确认的其他交付渠道。当前候选处于本地复核阶段。 [生产目录检查](../../.agentwork/lensflow-20261202-wechat-release-check/production-public-contact-summary.json)

并行复跑预约日期规则的 3 项隔离流程测试，覆盖跨北京时间午夜重放、拒绝新提交的过去日期、改期失败保留原值和完整业务流程。 [预约流程回归](../../.agentwork/lensflow-20261202-wechat-release-check/booking-regression.log)

12 月 2 日已为时隙摄影工作室配置公开联系电话。生产公开目录与详情 API 均已读回用户提供的号码，小程序工作室页使用同一详情接口。此前目录未配置电话的缺项已解决。 [公开接口回读](../../.agentwork/lensflow-20261202-wechat-release-check/production-public-contact-readback.json)
