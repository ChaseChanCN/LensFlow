# LensFlow — Landing Visual Update & Next Sprint Handoff

完成日期：2026-11-10，Asia/Shanghai（实现与部分截图开始于11月9日）。工作区：`C:/Users/Chase/Desktop/LensFlow`。分支仍为 `design-system`，HEAD仍为 `02eeb17bf3e7c35be9486bf84e0d854098450e81`。未提交、推送或部署。

本文件接续 [Identity R3.1交接](LENSFLOW_IDENTITY_R3_1_HANDOFF.md) 与 [本地收尾报告](LENSFLOW_IDENTITY_R3_1_CLOSEOUT.md)。**旧文档中“正式/dashboard仍为R2”是此前状态；本轮已在当前本地源码切换为R3.1，云端未切换。**

## 1. 本轮结果与边界

| 项目 | 结果 |
| --- | --- |
| Landing视觉更新 | 三张用户原图正确接入；1920/1440/1280/768/390/375px深浅主题完成真实React检查和截图。 |
| 本地正式工作台 | `/dashboard` 使用已有R3.1；三身份实际密码登录和平台守卫检查通过；R2保留。 |
| 真实业务增量 | 现有PhotoWorkbench右栏新增可折叠“原图分析”，读取当前照片的真实服务端指标，不离开编辑页面。 |
| 工程验证 | 合并后11文件184项Vitest通过，TypeScript/Vite Build通过，Oxlint退出0并保留原6项警告。 |
| BROWSER_VERIFIED | 仅本机5173 React与owned 8002测试API、受控fixture身份及下述实际操作。 |
| PHONE_VERIFIED | **未达到**；本地三身份仍为controlled_fixture。 |
| REMOTE_NOT_DEPLOYED | 无SSH、ECS迁移/清理/镜像替换、前端发布或供应商调用。 |
| NOT_VERIFIED | 微信/HarmonyOS本轮真机、真实SMS/SMTP、在线PG f3迁移、完整订单选片到正式交付领取、本轮正式CLS/弱网性能测量。 |

主工作树的原有未提交成果保留。没有运行身份reset、修改身份记录、清理数据库、删除其他worktree或操作同机其他项目。本轮源代码范围为13个源/测试文件与6个新增静态资源文件，不是整仓dirty清单。

## 2. Landing素材接入

源文件仍在用户桌面，前端按现有Vite约定放于 `frontend/src/assets/landing/`。原PNG复制后SHA256与桌面源文件一致；页面引用另生成的无损WebP。所有像素包括透明像素的RGBA字节逐一比较相等，**没有缩放、反色、重绘或改变图中文字**。

| 素材 | 尺寸/透明性 | 原PNG字节 | 页面WebP字节 | 用途 |
| --- | --- | ---: | ---: | --- |
| black | 1122×1402，RGB不透明 | 4,742,855 | 2,644,048 | 深色Hero星象版画 |
| white | 1217×1293，RGBA透明 | 3,350,230 | 1,775,930 | 浅色Hero天使雕塑 |
| Landing | 1113×1414，RGBA透明 | 4,007,928 | 2,308,114 | 三张原有流程卡片之后、原footer之前的独立品牌装饰 |

完整校验见 [asset-verification.json](next-sprint-evidence/asset-verification.json)。WebP较原PNG分别减小约44%、47%、42%。这不是重新生成的AI图。

实现：

- `LandingArtwork.tsx` 的Hero子组件读取现有 `useMaterialTheme()`；只渲染对应主题的一张图，主题切换时以theme作为React key替换旧img，初始直接沿用已有持久主题。未改变主题存储或切换逻辑。
- Hero使用 `object-fit:contain` 和固定的可用图像区域，完整呈现人物、翅膀、星象和边框；图像与文案分区。深色图仅对img使用screen混合，以同色背景承接其不透明黑底；没有更改全页背景。
- 保留全部Hero文案、按钮、导航和三张流程卡片原顺序。只停止该Hero挂载ParticlePortrait；原粒子组件、公共源码及资源均保留，没有改其他页面粒子效果。
- 新 `landing-artwork.css` 仅命中新素材及其Hero上下文。共享 `site.css` 与改前备份hash一致，未改全局tokens。移动端仅把新图区域放在原copy上方、缩小至约293–304px高，不将图片压在标题/CTA上。
- Hero带原始width/height、eager/high优先级和async解码；品牌图带width/height、lazy/low及async解码，保持透明且无额外动画、重复大Logo或登录注册入口。浏览器自行决定lazy请求时机，不能保证一定滚动后才下载。

图像区域有尺寸预留，深浅主题的copy位置读回一致，所查状态没有可见加载跳动；**未采集正式CLS数值或弱网性能分数，不据此宣称Lighthouse通过。**

### 响应式与点击证据

[browser-checks.json](next-sprint-evidence/browser-checks.json) 包含12个断点/主题组合的DOM读回：documentWidth等于viewportWidth、图像complete/naturalWidth正确、object-fit=contain、图像区域完整落在Hero内、与copy不重叠、主CTA中心未被遮挡、品牌图不横向溢出。

截图均为真实视口截图，**不是整页或真机**。实际高度以 [screenshot-manifest.json](next-sprint-evidence/screenshot-manifest.json) 为准：1280浅色889px，375深浅843px，其余375/390等按各自捕获值记录，未强行标成统一高度。

- `landing-{1920,1440,1280,768,390,375}-{light,dark}.jpg`：完整Hero与原有CTA。
- `landing-brand-1440-{light,dark}.jpg`：品牌装饰、前排流程卡片与footer的关系。
- `landing-cta-login-390.jpg`：主CTA点击后的真实登录目标页。
- 实际点击了Hero主CTA→`/login`、Hero次CTA→`/register`、公共登录/注册导航；没有提交注册或发送短信。深浅主题图由正常主题按钮切换。

首次连续resize截图存在捕获滞后，已单独保存在 `.agentwork/next-sprint/screenshot-attempt1/`；1920/768/390的异常图已分开resize和capture重拍，最终14张Landing图经逐图视觉检查合格。没有修图掩盖裁切，也没有把联系图当浏览器证据。

## 3. R3.1本地正式路由

| 路由 | 当前实现 |
| --- | --- |
| `/dashboard` | 现有DashboardR3Preview，`preview=false`，不显示候选条，returnTo使用/dashboard。 |
| `/dev/dashboard-r3` | 原候选入口继续保留，preview=true、独立滚动存储scope。 |
| `/dev/dashboard-r2` | 仅本地DEV可用的R2回退入口，原DashboardPage未删除。生产构建不开放此dev路由/返回目标。 |
| `/platform/companies` | 平台独立公司审核，原守卫不变。 |

这次改动会进入新的前端构建，但**构建成功不等于已发布ECS**。没有重新设计Dashboard CSS，也没有扩大业务权限。

实际浏览器：

- 公司管理员#2实际登录后进入/dashboard，管理待办优先、本人合法订单#2为辅助创作；进入修图的嵌套returnTo最终为/dashboard。
- 摄影师#3实际登录后进入/dashboard，本人订单#1创作优先，无成员管理入口；原图分析标签为#1，未残留#2面板。
- 平台管理员#1实际登录、再直接访问/dashboard，均落到/platform/companies；切换已审核筛选能读到时隙摄影，无摄影工作区入口。没有点击审核/停用或改变公司。
- 管理员通过工作台→照片#2编辑器→订单#2→返回工作台，最终准确回到/dashboard。
- 本地/dev/dashboard-r2实际加载旧版布局；点击顶部工作台回/dashboard后重新出现R3根节点，没有候选条。

对应截图：`dashboard-company-admin-official.jpg`、`dashboard-photographer-official.jpg`、`platform-admin-official-redirect.jpg`、`dashboard-r2-local-fallback.jpg`。

若需要本地回退，先使用dev R2查看；真正把/dashboard接回R2只需审查后恢复App.tsx该Route的组件为保留的DashboardPage，不回滚身份/权限/数据库或整个工作树。改前目标文件保存在 `.agentwork/next-sprint/route-baseline/`。

## 4. 本轮真实业务改进：工作台原图分析

缺口检查确认：原PhotoWorkbench只有几何、调整、历史和导出工具，当前照片质量分析在订单/独立分析页，编辑时无法直接核对。本轮没有创建第二套编辑器，而是在现有右栏集成 `PhotoAnalysisPanel`。

数据流：现有订单照片元数据核对成功 → 挂载独立面板 → 复用 `PhotoAnalysisSummary` → 认证GET `/api/v1/photos/{photo_id}/analysis` → 真实指标与状态。

- QueryKey含user/order/photo；使用现有AbortSignal，校验返回photo_id，避免迟到请求覆盖新照片。
- 元数据尚未确认归属时不请求分析；404显示等待分析，其他错误显示真实错误及重新读取；缺失指标显示“—”，不编造评分。
- 显示清晰度、亮度、高光/暗部比例、既有质量/风险建议及人工复核状态。
- 明确标注：**基于上传原图，不随修图参数重新分析；复核状态以服务端为准。** 面板只读，不会自动提交人工复核。
- 可点击折叠、Enter展开。新增CSS仅限该面板，未改原图像处理、缩放拖拽、几何、草稿、历史、全尺寸导出或成品保存逻辑。

实际页面 `/orders/2/photos/2/edit?...`：私有JPEG、草稿已保存和分析同时可见，服务端清晰度1208.0、亮度77.0、高光2.6%、暗部20.1%、未复核。执行面板折叠/键盘展开、100%→125%缩放、真实指针拖拽和适应视口恢复；调整仍0，未保存成品或提交交付。摄影师照片#1也读到其自身分析面板；两张照片来自同一真实JPEG测试样本，指标相同不是串图证明。

截图：`workbench-analysis-photo2-{dark,light}.jpg`、`workbench-analysis-pan-dark.jpg`、`workbench-analysis-photo1-light.jpg`。同一订单目前只有一张测试照片，**本轮没有把这些截图称为同订单快速切图验收**；取消/过时响应隔离由定向测试覆盖。

### 主线现状和下一步

当前本地两订单仍为WAITING_REVIEW、成品数0，本轮只改进了分析阅读，不宣称完整业务闭环已新验收。已有 `DeliveryRenditionPicker` 和 `RenditionCard` 支持选择ready成品进入正式交付，不应再重写一套。

下一轮先在受控本地订单沿现有状态机验证：人工复核/发布选片 → WAITING_SELECTION → 客户CAS选片提交 → WAITING_RETOUCH → 修图预览/版本 → WAITING_CLIENT_CONFIRM → 客户确认 → WAITING_DELIVERY → 从ready成品选择并确认正式交付 → C端授权领取。PhotoWorkbench可以提前编辑/保存私有成品，但这不等于跳过选片与客户确认。`backend/app/services/order_state.py` 和 `backend/app/api/v1/deliveries.py` 的合法状态/权限仍是权威，不能靠按钮绕开。

## 5. 实际测试和证据

最终合并命令（frontend目录）：

```text
npx vitest run --config vite.config.ts src/pages/LandingPage.test.tsx src/pages/photographer/DashboardR3Preview.test.tsx src/components/business/BusinessRoute.test.tsx src/utils/dashboardPreviewNavigation.test.ts src/utils/businessNavigation.test.ts src/components/photo-editor/PhotoAnalysisPanel.test.tsx src/components/order-photos/OrderPhotoManager.test.tsx src/pages/photographer/PhotoEditorPage.test.tsx src/components/photo-editor/history.test.tsx src/components/photo-editor/SaveRenditionButton.test.tsx src/components/Layout.test.tsx --maxWorkers=2
npm run build
npm run lint
```

结果：**11文件184项通过**；tsc-b/Vite通过；Oxlint退出0、原6警告（ParticlePortrait、DarkroomVideoBackground、Checkbox、AssetGrid），未关闭检查。先前单独的3/113/47项测试与最终集合重叠，不再累计。最初build发现新测试误用Testing Library不支持的exact选项，已修正并重新通过最终构建；没有改变产品逻辑迁就测试。

日志：[combined-tests.log](next-sprint-evidence/combined-tests.log)、[build.log](next-sprint-evidence/build.log)、[lint.log](next-sprint-evidence/lint.log)。没有后端源码改动，本轮未重跑前轮362项后端回归或任何完整S1/Docker部署测试。

[source-sha256.json](next-sprint-evidence/source-sha256.json) 冻结19个明确目标文件，不是全仓归属清单。[local-state.json](next-sprint-evidence/local-state.json) 是owned本地库只读快照：f3c4a7b9d10e、integrity=ok、FK错误0；users4/公司1/成员2/预约3/订单2/照片2/分析2/timeline6/成品0，成员能力状态与上一阶段一致。正常登录/注销仍经现有会话机制；未修改身份或业务状态。

## 6. 受影响源码清单

现有文件修改8个：

- `frontend/src/App.tsx`
- `frontend/src/pages/LandingPage.tsx`、`LandingPage.test.tsx`
- `frontend/src/pages/photographer/DashboardR3Preview.tsx`、`DashboardR3Preview.test.tsx`
- `frontend/src/utils/businessNavigation.ts`、`dashboardPreviewNavigation.test.ts`
- `frontend/src/components/photo-editor/PhotoWorkbench.tsx`

新增组件/测试/CSS 5个：

- `frontend/src/components/material/LandingArtwork.tsx`、`landing-artwork.css`
- `frontend/src/components/photo-editor/PhotoAnalysisPanel.tsx`、`PhotoAnalysisPanel.test.tsx`、`photo-analysis-panel.css`

新增资源6个：`frontend/src/assets/landing/{black,white,Landing}.{png,webp}`。另有本交接和证据文件，不将它们计入产品组件。目标改前保护位于 `.agentwork/next-sprint/{landing-baseline,route-baseline,workbench-baseline}`；没有覆盖原有未提交工作。

## 7. 微信与HarmonyOS接续

本轮只读审计两个客户端，没有改动或声称设备验证通过。

**微信**：`LensFlow-Wechat/miniprogram/config/env.ts` 使用production HTTPS、useMock=false、原生手机号启用；login/wechat-phone、companies、booking、customer-orders、selection-controller、customer-delivery和MediaGrant下载模块均已存在。预约已有换公司清除摄影师、可跳过选择、过时响应/幂等处理；选片有revision/CAS。下一轮在新版后端获准部署后，用普通客户在手机验证公司目录→可选摄影师/跳过→提交预约→对应B端读回，再走选片确认和正式交付领取。保留wx.login/getPhoneNumber，不改成SMS。历史路演成功记录不作为本轮f3真机通过。

**HarmonyOS**：`C:/Users/Chase/Desktop/LensFlow-HarmonyOS/entry/src/main/ets/services/RuntimeConfiguration.ets` 的ACTIVE_CONFIG仍指向MOCK_CONFIG；已有LiveCompany/Selection/Delivery Repository、BookingWorkflow、原生SMS/安全Token和MediaGrant预览实现。首先准备明确LIVE配置、调试签名和可用设备，再验证HTTPS/SMS、AssetStore跨进程恢复、注销、公司预约/选片/交付。没有设备时保持NOT_VERIFIED，不重复启动失败模拟器或用WebView替代原生。

## 8. SMS/SMTP与发布准备

没有读取/输出真实供应商密钥、OTP或Token，也未启用真实发信。现有DPAPI测试凭据仅用于正常本地登录表单，不向浏览器注入Token；测试身份保持controlled_fixture。

SMS参数位于 `backend/app/core/config.py`：SMS_ENABLED、SMS_PROVIDER=aliyun、AccessKey ID/Secret（可选STS）、稳定SMS_CODE_PEPPER、签名及注册/登录模板、持久限流和SMS_REAL_SEND_ALLOWLIST。代码中的默认签名/模板不证明供应商当前审核/余额可用。facade和Aliyun最终边界均保留白名单；mock仅test，challenge来源不允许跨provider混用。真实闭环需新的小额度、号码/期限/累计配额明确的窗口，由持有人在正常UI输入验证码，不复用已过期试点。

SMTP所需参数为 EMAIL_ENABLED、EMAIL_PROVIDER=smtp、EMAIL_CODE_PEPPER、TTL、HOST/PORT/USERNAME/PASSWORD、USE_SSL、FROM_ADDRESS。**email_provider.py当前直接拒绝APP_ENV=staging，单填参数不能开通。** 后续需审查默认关闭、收件人/配额/有效期受限的Staging邮件策略，不能改环境名绕过。真实收件、绑定/更换/解绑与同User ID登录仍未验证；旧User.email不等于已验证EmailIdentity。

### 云端差异与准确准入

- 本地目标schema=f3c4a7b9d10e，前序f2b4c6d8e090。f3在线PostgreSQL迁移尚未演练，只有此前offline DDL证据。
- 最后保存的云端证据 `deploy/roadshow/DEPLOYMENT_STATUS.json` 观察于2026-11-03：f2、API source前缀32e5191f538f、image前缀bdeee6cf6000、webPublished=false。**不是11月10日现场核验**；其认证窗口于11月3日22:58:53过期，历史ACTIVE字段不可当当前批准。
- 需要新只读范围核实当前Engine/Project/Compose层、API镜像/source、PG版本/revision、库/角色/卷、管理员可用登录与原服务健康。本轮没有新的SSH权限，不复用历史预算。
- f3回填使非photographer成员的摄影能力/预约资格关闭；此前云端已开放预约的创始人User6会受到影响，需本人通过新UI分别开启摄影能力和预约资格，不自动代开，不导入本地#2替代。先在恢复库核对现存用户/身份、角色、唯一索引、约束和回填锁影响。
- 发布前确保获准管理账号仍有合法登录方式；审查旧Staging existing-admin-only口径与新可信手机号/验证邮箱密码解析的一致性，不能擅自补verified或放宽兼容开关解决。
- 做新源码/API镜像/前端包身份；对准确目标PG做私密一致性custom dump和必要媒体备份，保留大小/SHA、revision和表数；在独立恢复库pg_restore并实际演练f2→f3，检查User ID/Identity、JWT撤销、外键及权限。备份不进入Web包。
- 复核后提交精确迁移、API/前端替换、配置及proxy检查/刷新范围，再执行远端写入。保留Project、PG卷、JWT/Pepper、Compose各层和其他网站/服务/CDN/DNS，不自动清库。
- 降级遇到邮箱/fixture身份等会拒绝，不能把alembic downgrade f2作为通用自动回退，也不能直接恢复旧Auth镜像。优先兼容前滚/关闭新入口；若需数据库恢复，另获准确批准，停写并保留当前状态，不能覆盖活库或删卷。

## 9. 下一轮准确入口

1. 先读本文件，再读其证据；旧R3.1交接的R2正式状态已由本轮更新。
2. 本地页面：`http://127.0.0.1:5173/`、`/dashboard`、`/dev/dashboard-r2`；当前owned API仍为8002。浏览器最后保留首页与公司管理员正式工作台，临时viewport已reset。
3. 不重做Landing/Dashboard/身份；优先用现有功能完成一张真实JPEG的“复核→选片CAS→修图版本→客户确认→ready成品正式交付→授权领取”验收，记录实际卡点再作最小改进，不提前改状态。
4. 并行准备隔离PG16 f3真实迁移与恢复演练；远端只读准入/部署另获批准。原生端按实际LIVE/设备条件验证，不把本地fixture或历史成功当本轮云端结果。

本轮最低交付A/B/C/D均已完成到上述明确范围。后续不因本地通过自动发布ECS，不发送真实短信/邮件，不重置本地数据。
