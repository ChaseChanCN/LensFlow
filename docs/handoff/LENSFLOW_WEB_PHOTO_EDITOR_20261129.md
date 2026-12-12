# LensFlow 网页修图工作台 · Lightroom 网页端能力表

资料核对始于 2026 年 11 月 29 日，画笔与辉光条目于 11 月 30 日补核。对照范围是 Adobe Lightroom **网页端**的照片编辑工作流，以及 LensFlow 摄影师从订单照片进入的修图工作台。

## 能力对照

| 能力 | Lightroom 网页端 | LensFlow 本轮结果 | Adobe 官方资料 |
| --- | --- | --- | --- |
| 全局光线 | 曝光、对比度、高光、阴影、白色色阶、黑色色阶 | 已有曝光和对比度。本轮增加后四项，用于调节不同亮度范围。 | [光线](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-light.html) |
| 曲线 | 使用点曲线调整色调 | RGB 总曲线及红、绿、蓝通道支持自由加点、删点、拖动输入和输出，使用平滑分段插值。图内显示对应通道的输入直方图。 | [点曲线](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-light.html) |
| 全局颜色 | 色温、色调、自然饱和度、饱和度 | 已有饱和度。本轮增加 JPEG 相对色温、绿—洋红色调与自然饱和度。 | [颜色](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-color.html) |
| 分色 | 混色器支持调整目标颜色的色相、饱和度、明度，点颜色支持取样和范围精调 | 支持 8 个色带的 HSL 和最多 6 个照片取样点。每个样本可调整匹配范围、色相、饱和度和明度，并可叠加显示匹配区域。 | [混色器与点颜色](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-color.html) |
| 分区色彩分级 | 阴影、中间调、高光着色，支持混合和平衡 | 支持三个色调区域的色相和着色强度，混合控制过渡宽度，平衡控制分级偏向阴影还是高光。旧草稿使用原来的默认过渡。 | [色彩分级](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-color.html) |
| 效果 | 纹理、清晰度、去朦胧、暗角、颗粒与辉光。辉光可选样式、精调并应用到蒙版。 | 支持纹理、清晰度、去朦胧、暗角、颗粒和全局高光辉光。暗角有中点、羽化、圆度和高光保留，颗粒有强度、大小和粗糙度，辉光有强度、半径、阈值和暖度。多种辉光样式与局部辉光待实现。 | [效果](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-effects.html) |
| 细节 | 锐化、明度和色彩降噪，带半径、细节等进阶子项 | 锐化支持半径、细节、蒙版。明度降噪支持细节、对比度，色彩降噪支持细节、平滑度。 | [细节](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/adjust-details.html) |
| 局部修图 | 线性、径向、画笔、颜色及亮度范围、深度范围、AI 蒙版 | 支持线性、径向、亮度范围、颜色范围和画笔五类蒙版，各蒙版可调曝光和色温。每张照片最多 8 个独立画笔选区，可命名、开关效果、单独查看和删除。画笔支持涂抹、擦除、大小、羽化、流量、密度、选区总量和逐笔撤销。自动蒙版根据落笔颜色和连通性约束笔迹，可调颜色容差。深度范围与 AI 蒙版待实现。 | [线性渐变](https://helpx.adobe.com/lightroom/web/edit-photos/apply-masks/create-mask-with-linear-gradient.html) · [径向渐变](https://helpx.adobe.com/lightroom/web/edit-photos/apply-masks/create-mask-with-radial-gradient.html) · [亮度范围](https://helpx.adobe.com/lightroom/web/edit-photos/apply-masks/create-mask-with-luminance-range.html) · [颜色范围](https://helpx.adobe.com/lightroom/web/edit-photos/apply-masks/create-mask-with-color-range.html) · [画笔](https://helpx.adobe.com/lightroom/web/edit-photos/apply-masks/create-mask-with-brush.html) |
| 预设与跨照片应用 | 应用、自建预设，跨照片复制和粘贴编辑 | 支持三款内置预设和按账户保存在本浏览器的自建预设。支持同订单逐张或多选批量粘贴。目标照片保留自己的几何和局部蒙版。批量窗口可查看结果、重试失败项以及按版本撤销。 | [应用预设](https://helpx.adobe.com/lightroom/web/edit-photos/use-presets/apply-presets.html) · [自建预设](https://helpx.adobe.com/lightroom/web/edit-photos/use-presets/create-new-presets.html) · [批量编辑](https://helpx.adobe.com/lightroom/web/create-albums-and-organize-photos/add-and-organize-photos/copy-and-paste-batch-edits.html) |
| 审片和版本 | 查看原图、对比照片、访问先前编辑版本 | 支持一键原图切换、RGB 直方图和剪切比例。点击直方图下方的比例可在预览上分别标出阴影和高光剪切。已有草稿恢复、撤销重做与私有成品版本。 | [详情视图](https://helpx.adobe.com/lightroom/web/get-set-up/learn-the-basics/tour-the-workspace.html) · [照片对比](https://helpx.adobe.com/lightroom/web/get-set-up/learn-the-basics/compare-photos.html) |
| 裁剪与几何 | 比例裁剪、旋转、翻转、拉正和透视校正 | 支持比例裁剪、90°/180° 旋转、翻转和细角度拉正。拉正范围为 ±45°，步长 0.1°，带参考线。透视校正待实现。 | [裁剪](https://helpx.adobe.com/lightroom/web/edit-photos/crop-and-rotate/crop-and-resize-images.html) · [几何](https://helpx.adobe.com/lightroom/web/edit-photos/crop-and-rotate/adjust-image-geometry.html) |
| 配置文件与镜头 | 色彩配置文件、色差与镜头校正、景深模拟 | JPEG 解码沿用已有 ICC 转换。相机及镜头配置文件、镜头模糊待实现。 | [色彩配置文件](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/use-profiles.html) · [光学](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/apply-optics.html) · [镜头模糊](https://helpx.adobe.com/lightroom/web/edit-photos/apply-effects/apply-lens-blur.html) |
| 修复与智能动作 | 手工移除、修复、仿制、生成式移除与快速操作 | 本轮能力集中在曝光、颜色、局部渐变与像素细节。修复与智能动作待实现。 | [手工移除](https://helpx.adobe.com/lightroom/web/edit-photos/remove-objects/remove-objects-manually.html) · [生成式移除](https://helpx.adobe.com/lightroom/web/edit-photos/remove-objects/remove-objects-with-gen-ai.html) · [快速操作](https://helpx.adobe.com/lightroom/web/edit-photos/apply-actions/edit-photos-with-quick-actions.html) |
| 输出 | 下载编辑后的照片，可配置导出选项 | 沿用全尺寸 sRGB JPEG 下载与私有成品保存。新调整进入两条出图链路。 | [下载照片](https://helpx.adobe.com/lightroom/web/share-your-work/review-and-download/download-photos.html) |

## 实现与接手

- 工作台入口是 `/orders/:id/photos/:photoId/edit`。更改高级工具时保存参数 v3。几何参数继续使用原有结构。草稿与成品快照使用现有 JSON 列，数据库无需迁移。
- 前端从不可变的照片基准计算 512/1024 像素预览，短暂停顿后请求服务端校对。后端使用同一套 v3 参数保存全尺寸 JPEG。v1/v2 保留原有算法。空间滤镜使用按输出尺寸缩放的邻域半径，服务端以带重叠区域的条带处理像素。
- 直方图从画布当前显示的 JPEG 预览抽样。蒙版叠加和原图对照属于查看状态。预览的纯黑比例统计三个通道均为 0 的像素，高光剪切比例统计任一通道到达 255 的像素。
- 前端从 `frontend/src/components/photo-editor/AdvancedEditPanel.tsx`、`frontend/src/utils/advancedImagePixels.ts` 接手。后端从 `backend/app/schemas/image_edit.py`、`backend/app/services/advanced_image_pixels.py` 接手。
- 本轮实现面向现有 JPEG 修图。高级算法使用 LensFlow 的参数定义。部署时需先让 API 支持本次扩展后的 v3，再上线新前端。上线后回退后端时应保留自由曲线和新增参数的读取和渲染能力，以便打开已经保存的草稿和成品快照。

## 首轮验收记录

使用独立 SQLite 数据库、上传目录和本地 API，通过正常的订单照片路由验收。证据目录为 `.agentwork/web-photo-editor-20261129/`。

| 检查 | 结果 |
| --- | --- |
| TypeScript 与生产构建 | `npm run build` 通过 |
| 前端定向回归 | 16 个测试文件，133 项通过，覆盖工作台、视口、历史、草稿、API 与旧编辑算法 |
| 后端 v3 用例 | 8 项通过，覆盖参数约束、中性设置兼容、渐变衰减、条带边界和真实出图 |
| 后端已有图像回归 | 89 项通过、5 项失败。五项均因旧 fixture 签发的管理员 Token 缺少角色声明，当前鉴权返回 401，测试期望 403。隔离工作副本移除 v3 实现后，五项失败均复现。 |
| 浏览器交互 | Edge 1440、390、320 像素视口通过。已验证拖动曲线点、蒙版覆盖范围、原图像素切换、预设撤销重做、刷新恢复与切图往返。320 和 390 像素宽均无横向溢出。 |
| 浏览器预览像素 | 874 × 1024 预览启用曲线、分色、分级和渐变等组合时，本地与服务端的平均绝对差为 1.153，均方根差为 1.675，单位为 8 位 RGB 码值。调整前后的平均绝对差为 15.025。 |
| 导出与成品 | 全尺寸 1551 × 1818 JPEG 下载与私有成品库中的可读文件 SHA-256 一致。两张输入照片的 SHA-256 与测试前一致。 |
| 静态检查 | 本轮 Python 文件 Ruff 通过，相关 Git diff 无空白错误 |

浏览器记录为 `browser-result.json`，截图包括 `desktop-edited-curve.png`、`desktop-mask.png` 和 `mobile-hsl.png`。测试照片无原图分析记录，故分析端点返回 404，工作台显示等待分析。

本地 6000 × 4000 随机像素压力样本在组合开启混色、曲线、空间滤镜与渐变时，服务端高级处理阶段耗时约 21.8 秒。该测量独立于 JPEG 编解码和网络环境。

## 自由曲线与进阶修图

- 新旧曲线结构都由 v3 草稿和成品快照读取。固定五点旧草稿按原有线性算法渲染。编辑旧曲线时才保存为自由点结构。两端固定在输入 0% 和 100%，可调整输出。中间点可自由移动，画布记录到 0.01%，每个通道最多 24 点。
- 曲线图显示输入分布。RGB 总曲线用调整前的采样明度，各单色通道用 RGB 总曲线处理后、对应通道曲线处理前的采样值。工作台顶部保留成品预览的 RGB 直方图和剪切比例。
- 进阶参数的默认值与已有草稿兼容。暗角和细节子参数随所属强度控制生效。颗粒在裁剪后的归一化画面坐标中可重复生成，保持同一参数导出一致。
- 曲线编辑入口为 `frontend/src/components/photo-editor/CurveEditor.tsx`。前后端曲线计算分别为 `frontend/src/utils/toneCurve.ts` 与 `backend/app/services/tone_curve.py`。

### 本轮独立验收

证据目录为 `.agentwork/web-photo-curve-20261129/`。验收沿用独立 SQLite、独立文件目录和测试摄影师账户。

| 检查 | 结果 |
| --- | --- |
| 曲线互动 | 在画布添加控制点，横纵拖动至 43.7% 输入和 58.6% 输出，验证加删点、红蓝通道直方图切换和直方图实际绘制 |
| 编辑恢复 | 验证多种调色、径向蒙版及其反转、两种蒙版叠加、预设撤销和重做、刷新与切图恢复 |
| 组合出图 | 874 × 1024 本地与服务端预览平均绝对差 1.421 个 8 位 RGB 码值。1551 × 1818 导出 JPEG 和私有成品 SHA-256 一致，两张输入 JPEG 的哈希未变化。 |
| 窄屏 | Edge 390 和 320 像素视口无横向溢出 |
| 自动化 | 生产构建、136 项前端定向回归、13 项后端进阶测试与 Ruff 检查通过 |

`curve-result.json` 记录单独曲线验收，`browser-result.json` 记录与颗粒、细节和径向蒙版组合验收。组合测试中遇到一次预览 429，重试后完成校对。测试照片的原图分析接口返回 404。截图为 `free-curve.png`、`effects.png` 与 `radial-overlay.png`。

## 点颜色与跨照片调色

- 点颜色样本取自应用裁剪和几何、全局光色、局部渐变及 HSL 后的像素，随后统一进入点颜色、分级和曲线。匹配权重由色相距离、饱和度和明度差计算。各样本以同一个输入颜色计算权重，可叠加调整。取样预览和黄色匹配叠层属于查看状态。
- 点颜色入口为 `frontend/src/components/photo-editor/PointColorPanel.tsx`。预览与输出算法分别在 `frontend/src/utils/pointColor.ts` 和 `backend/app/services/point_color.py`。
- 调色复制存在当前工作台内存，按账户及订单限定。粘贴替换目标的全局调色，包括曲线和点颜色。目标照片的几何、线性蒙版、径向蒙版与原片都保留。粘贴作为一个历史操作，走已有草稿的并发校验与自动保存。

### 点颜色与复制粘贴验收

证据位于 `.agentwork/web-photo-point-color-20261129/`。Edge 实测通过订单修图页完成以下操作。

| 检查 | 结果 |
| --- | --- |
| 点颜色取样 | 从人像取得 RGB 255/194/168。匹配范围由 50 缩至 12 时，明显着色的采样像素由 14,264 变为 2,630。Escape 取消取样前后草稿 revision 一致。 |
| 预览与手机布局 | 点颜色本地和服务端的平均绝对差为 0.164 个 8 位 RGB 码值。390 像素视口能取第二个样本，焦点返回取色按钮，页面无横向溢出。 |
| 同订单粘贴 | 切图粘贴后，目标保留旋转和两种局部蒙版，点颜色及全局调色随粘贴保存。撤销、重做、刷新恢复通过，源草稿 revision 保持一致。 |
| 保存与导出 | 目标的 606 × 517 JPEG 下载和交付库成品 SHA-256 一致，两张原图的 SHA-256 与验收前一致。 |
| 自动化 | 生产构建通过，18 个文件的 138 项前端回归、16 项后端进阶测试通过，相关 Python Ruff 与 diff 检查通过。 |

浏览器记录为 `browser-result.json`，截图为 `point-color-range.png` 与 `mobile-point-color.png`。测试数据没有原图分析记录，分析接口返回 404。

## 自建预设与批量调色

- 「调色预设」可以把当前全局调色保存为命名的自建预设。可应用、重命名和删除。预设按账户存在浏览器，可跨订单使用。配方范围与复制调色一致，包含曲线和点颜色等全局参数。
- 从来源照片复制调色后，可打开「批量粘贴调色」，勾选同订单中其他已加载的 JPEG 照片。逐张读取目标草稿，再按目标草稿的 revision 与原图指纹写入。每项独立报告应用、参数相同或失败。停止操作等待当前照片结束，跳过余项。
- 在同一批量窗口可撤销已应用的结果。撤销只在应用后的 revision 仍匹配时还原目标原有参数。已经被他人修改的草稿保留对方的调整。原先无草稿的照片在撤销时还原为初始编辑参数。
- 入口分别是 `frontend/src/components/photo-editor/CustomPresetPanel.tsx` 和 `frontend/src/components/photo-editor/BatchColorDialog.tsx`。批量操作沿用现有草稿 API，无新增数据库表。

### 预设与批量验收

验收证据位于 `.agentwork/web-photo-presets-batch-20261129/`。Edge 通过真实订单照片页验证预设保存、刷新、重命名、重名提示、应用、撤销重做和删除。应用时目标照片的旋转和蒙版保持一致。

批量测试在同一订单选择两张照片。发起操作后，从另一会话更新其中一张，服务端实际返回 409，另一张照常保存。重试成功并保留目标最新的裁剪和翻转。随后又验证批量撤销不会覆盖较新的草稿、停止只影响余项、390 像素视口无横向溢出，以及三张原片 SHA-256 一致。原始结果分别为 `preset-result.json` 与 `batch-result.json`。

## 细角度拉正与亮度范围

- 拉正在 90° 旋转和翻转后、矩形裁剪前执行。保持画布原比例，自动缩放填满四角。水平或垂直翻转时反转已保存的拉正角度，矩形裁剪仍随内容一起变换。参数记录在 v3 的几何 JSON 中，零角度沿用已有无重采样路径。
- 亮度范围根据应用基本参数与细节处理后的输入明度选区，在局部曝光和色温改变之前计算覆盖率。上下限之间全选，羽化延伸到范围两侧，反转使用互补权重。调色预设和跨图粘贴保留目标原有的亮度蒙版。
- 接手入口为 `frontend/src/components/photo-editor/GeometryPanel.tsx`、`frontend/src/utils/imageGeometry.ts`、`backend/app/services/image_geometry.py`，以及 `frontend/src/components/photo-editor/LocalMaskOverlay.tsx` 和前后端高级像素处理。

### 拉正验收

Edge 中验证了输入 8.7°、翻转后为 −8.7°、比例裁剪、仅重置角度、撤销后刷新恢复。浏览器预览与服务端校对的平均绝对差为 1.406 个 8 位 RGB 码值。归一化裁剪边缘向图像像素取整后的出图为 1552 × 1551，下载文件与交付库 SHA-256 一致。原片哈希一致。证据为 `straighten-result.json` 和 `straighten-guide.png`。

### 亮度范围验收

Edge 中验证了亮度范围 72–94%、羽化与局部曝光 −0.8 EV。反转前后每个叠层像素互补，叠层开关前后草稿版本一致。预设应用保留蒙版，撤销、刷新恢复和全尺寸出图通过。浏览器预览与服务端校对的平均绝对差为 0.715 个 8 位 RGB 码值。下载文件和交付库 SHA-256 一致，原片哈希一致。证据为 `luminance-result.json` 和 `luminance-mask.png`。

最终版本复跑自建预设与批量用例通过。进一步用带 −3.6° 拉正和亮度蒙版的目标照片验证了批量粘贴保留这两个参数，批量撤销恢复完整目标草稿。证据为 `interoperability-result.json`。

本轮最终生产构建通过。20 个文件的 142 项前端定向回归、65 项后端几何与进阶编辑测试通过。相关 Python Ruff 与 Git diff 检查通过。测试订单没有原图分析记录。

## 2026-11-30 · 颜色范围蒙版与色彩分级精调

- 「局部调整 · 颜色范围」沿用画布取样，支持最多 6 个有效颜色样本。样本的色相、饱和度和明度共同决定匹配范围，叠层展示多个样本合并后的覆盖区域。可调范围宽度和羽化，可反转，局部调整有曝光和色温。
- 颜色范围与点颜色使用同一阶段的输入像素。颜色蒙版和亮度蒙版同时显示时，红色叠层使用同尺寸采样。调色预设、单张粘贴和批量粘贴保留目标自己的颜色范围蒙版。
- 「分区色彩分级」新增混合和平衡。默认混合 50、平衡 0，继承旧草稿的着色分布。没有分级着色时，两项参数不改变画面。
- 继续维护时可从 `frontend/src/components/photo-editor/ColorRangePanel.tsx`、`frontend/src/utils/pointColor.ts` 和 `backend/app/services/point_color.py` 接手颜色取样与匹配。色彩分级仍位于前后端高级像素处理模块。

### 颜色范围验收

Edge 在订单修图页取样人像与背景。单样本叠层覆盖 13,861 个采样像素，加入第二个样本后覆盖 72,931 个，收窄后覆盖 53,909 个。反转为逐像素互补。跨图粘贴保留目标蒙版，刷新参数恢复，全尺寸下载和交付库成品 SHA-256 一致，原片哈希保持一致。本地与服务端预览的平均绝对差为 0.669 个 8 位 RGB 码值。证据位于 `.agentwork/web-photo-color-range-20261130/`，文件为 `color-range-result.json` 和 `color-range-overlay.png`。

### 色彩分级验收

Edge 在同一张订单照片上分别调到混合 82、平衡 43，两次改变均产生不同的校对像素。色彩分级与颜色、亮度蒙版组合时，可显示两个蒙版的合成叠层。刷新恢复，下载和交付库成品 SHA-256 一致，原片哈希保持一致。本地与服务端平均绝对差为 1.202 个 8 位 RGB 码值。证据为 `grading-result.json` 与 `grading-controls.png`。

最终生产构建、21 个文件的 144 项前端定向回归、23 项后端进阶测试和相关 Ruff 检查通过。测试订单无原图分析记录。

## 2026-11-30 · 画笔蒙版与剪切警示

- 在「局部调整 · 画笔」进入绘制后，可用鼠标、触屏或笔指针直接在照片上涂抹和擦除。大小按照片短边百分比设置，笔尖内外圈显示羽化宽度。流量按笔划累积，一笔内反复覆盖使用该笔的最大覆盖值。方向键可移动笔尖，Enter 或空格可落点，Esc 可取消当前笔划并退出绘制。桌面在绘制模式下可按住 Alt 拖动平移。
- 每张照片有一组画笔选区，可调 ±2 EV 曝光及相对色温。每一笔包含当时的大小、羽化、流量和路径，松手后单独进入历史。清除整组画笔也可撤销。单张最多 64 笔、每笔最多 256 个轨迹点、合计最多 4096 个点。较长笔划会抽稀轨迹点。
- 笔迹在当前裁剪画面内用归一化坐标保存，再次裁剪或改变照片方向后应复核位置。即时预览、服务端校对和全尺寸输出使用相同的画面坐标与蒙版权重。旋转、裁剪、选区及两项调整随 v3 草稿恢复。历史撤销栈保存在当前编辑会话内。预设、单张粘贴和批量粘贴保留目标照片的画笔参数。
- 在 RGB 直方图下点击「纯黑」或「高光剪切」。蓝色对应 RGB 均为 0，红色对应至少一个通道为 255。警示根据正在显示的本地预览、服务端校对结果或原图重算。剪切警示是视口查看状态，导出和草稿继续使用照片的编辑参数。
- 画笔交互从 `frontend/src/components/photo-editor/BrushInteractionLayer.tsx` 接手。覆盖计算在 `frontend/src/utils/brushMask.ts` 和 `backend/app/services/brush_mask.py`。剪切计算在 `frontend/src/components/photo-editor/clippingWarnings.ts`，由 `PhotoViewport.tsx` 调用。数据库沿用既有 v3 JSON 草稿和成品快照。

### 画笔蒙版验收

Edge 用实际订单路由完成裁剪、涂抹、放大后擦除、Esc 取消、逐笔撤销重做、刷新恢复和清除后撤销。画笔中心叠层的 8 位透明度值从 86 降至 0，邻近保留区域为 86，羽化区域为 39，外部为 0。模拟触屏落点回读为照片内的 x=0.60、y=0.55。三处核对区域的本地与服务端预览平均差为 1.49–2.07 个 8 位 RGB 码值。

全尺寸 JPEG 为 1551 × 1552，下载与交付库成品 SHA-256 一致。与相同裁剪框的基准 JPEG 对比，涂抹区域的 RGB 平均绝对差为 32.19，擦除中心及选区外的取样区均为 0。三张验收原图的 SHA-256 一致。证据文件为 `brush-result.json`、`brush-export-pixel-result.json`、`brush-mask.png` 与 `brush-mobile.png`。

### 剪切警示验收

Edge 对当前画布逐像素核对警示层。对比度 100 的测试照片分别标出 128,874 个纯黑像素和 41,856 个高光剪切像素。切换原图、缩放和调整曝光后，标记继续跟随预览像素。两种警示可以分别关闭。单独开关警示未触发草稿写入，开关前后导出的 JPEG SHA-256 一致。证据文件为 `clipping-result.json` 与 `clipping-warnings.png`。

本批验收证据位于 `.agentwork/web-photo-brush-20261130/`。前端生产构建、32 个文件的 255 项前端回归、27 项后端进阶测试、Ruff 和 Git diff 检查通过。测试订单没有预先生成的原图分析记录。

## 2026-11-30 · 多组画笔选区

- 「局部调整 · 画笔 → 新增画笔选区」创建一组并进入绘制。每组有独立的名称、笔迹、曝光和色温。可关闭单组效果保留参数，也可删除后用历史操作恢复。曝光、色温在重叠区域按蒙版权重相加。画笔叠层在绘制或点击「查看选区」时仅标出当前组，视口的「蒙版叠加」显示所有启用选区和其他局部蒙版的合成覆盖。
- 每张照片最多 8 组，所有分组共用 64 笔和 4096 个轨迹点的上限。笔迹仍使用裁剪画面的归一化坐标。自建预设、单张粘贴及批量粘贴继续保留目标照片自己的局部选区。
- 前后端沿用 v3，以 `advanced.brush_masks` 保存分组。读到旧版 `advanced.brush_mask` 时，在内存中映射为启用的「画笔 1」。历史草稿与交付快照按需读取，无需数据库迁移。新版前后端应配套发布。交互主要位于 `BrushMaskPanel.tsx` 与 `PhotoWorkbench.tsx`，渲染位于 `frontend/src/utils/brushMask.ts` 与 `backend/app/services/brush_mask.py`。

### 多组画笔验收

Edge 在隔离订单中创建「人物提亮」和「背景压暗」。验收覆盖单组与合成叠层、隐藏后单独检查选区、删除和撤销、重做后保持退出绘制、刷新恢复以及跨图粘贴保留目标分组。390 像素宽的模拟触屏视口验证了查看选区会把画面滚到可见范围。

对 517 × 606 全尺寸输出取样，比对基准图后，两个调整区的加权亮度平均变化分别为 +29.89 和 −45.72 个 8 位码值，色温变化方向符合设置。关闭背景组后，背景取样区回到基准像素，人物取样区保持同样效果。输出 JPEG 与私有交付库成品 SHA-256 一致，测试原图哈希一致。

旧单组草稿及其交付快照可读取。读取后草稿的版本号和存储格式仍为原值。用旧草稿重导的 JPEG 与历史成品逐像素一致，两个文件的二进制差异仅出现在内嵌 sRGB ICC 配置文件的时间戳字节。

前端生产构建、32 个文件的 257 项前端回归、28 项后端进阶测试、Ruff 与 Git diff 检查通过。证据位于 `.agentwork/web-photo-brush-groups-20261130/`，包括 `groups-result.json`、`pixel-result.json`、`brush-groups.png` 与 `brush-groups-mobile.png`。测试订单无原图分析记录。

## 2026-11-30 · 笔刷密度与选区总量

- 涂抹模式提供 1%–100% 的笔刷密度。密度设定该笔能累积到的覆盖上限，流量控制每笔填补剩余覆盖的比例。低密度笔划保留已经达到更高覆盖的区域。擦除沿用笔刷大小、羽化和流量。每笔随 v3 草稿保存落笔时的密度。
- 每个画笔选区提供 0%–100% 的选区总量。它按同一比例缩放该组的曝光档数和色温调整，保留原参数和笔迹。0% 可暂时归零整组修正，仍可查看蒙版叠层。调整总量可在历史中撤销和重做。
- 前端即时叠层与后端输出使用同一笔划累计规则。选区总量在合并各组修正前计算。旧草稿、交付快照中缺失的密度和总量均以 100% 读取。参数沿用 v3 JSON 格式，无需数据库迁移。

### 笔刷密度验收

Edge 在实际订单修图路由以 40% 密度、50% 流量连续涂抹三笔，中心的叠层 Alpha 值依次为 24、36、42，对应约 20%、30%、35% 的覆盖。以 25% 密度重涂后该位置仍为 42，擦除后为 0，撤销擦除恢复 42。浏览器另验证了调整下一笔的密度只改变工具状态，以及刷过的笔划随草稿保存各自的密度。

### 选区总量验收

对同一张照片比较 0%、50%、100% 的 517 × 606 全尺寸输出。第一组选区取样的平均加权亮度变化分别为 0、+11.84、+23.54 个 8 位码值。对三张样图中共同处于中间亮度范围的 293 个取样像素做色温核对，50% 与 100% 的颜色偏移随总量增加。第二组选区和外部取样的比较差值为 0。50% 时本地预览与服务端预览在两组区域的 RGB 平均绝对差分别为 1.12 和 0.96。

撤销、重做和刷新恢复通过。50% 的全尺寸下载与私有交付库成品 SHA-256 一致。单组及多组旧稿重导与历史输出逐像素一致，跨进程的 JPEG 差异限于嵌入 ICC 配置文件的时间戳。相关生产构建、260 项前端回归、30 项后端进阶测试、Ruff 和 Git diff 检查通过。证据位于 `.agentwork/web-photo-brush-controls-20261130/`，包括 `controls-result.json`、`pixel-result.json` 与 `brush-controls.png`。

## 2026-11-30 · 画笔自动蒙版

- 在「局部调整 · 画笔」选择「涂抹」并开启「自动蒙版」。每笔以落笔点为颜色参考，在笔刷轨迹范围内保留相近且四邻接连通的区域。笔刷大小、羽化、流量、密度和选区总量可继续同时使用。颜色容差为 1%–100%，默认 45%，修改容差用于下一笔。
- 按当前构图的原始 sRGB 像素计算颜色。曝光、饱和度等调色调整使用已算出的蒙版权重。图像构图变化时根据新的取样坐标重算。各笔的容差随 v3 草稿保存，普通涂抹和擦除使用其各自原有规则，旧笔迹缺少此属性时按普通笔迹处理。
- 交互和即时叠层接在 `PhotoViewport.tsx` 与 `BrushInteractionLayer.tsx`。参考计算及连通筛选分别位于 `frontend/src/utils/brushAutoMask.ts` 和 `backend/app/services/brush_auto_mask.py`。参考图使用最长边 512 的画笔网格，服务端预览与全尺寸导出复用裁剪后、调色前的固定参考。

### 画笔自动蒙版验收

Edge 用 1600 × 1000 三色区测试图横跨相隔的两个同色区域。普通笔迹在三个取样点的叠层 Alpha 均为 120，自动笔迹在落笔区、隔断色块及远端同色区的 Alpha 依次为 120、0、0。撤销普通笔迹及刷新后均恢复自动选区。颜色容差随笔迹保存，切换工具或调容差本身未写入草稿。

将全局饱和度设为 −100 后，在保留同一原图选区的情况下做局部提亮。全尺寸 JPEG 核对中，连通区域的 RGB 平均绝对差为 61，另一颜色、隔开的同色区域及笔迹外取样的差均为 0。中心行上最后一个明显变化的横坐标是 607，隔断色块从 608 开始。四个取样区的本地与服务端预览逐像素一致。全尺寸下载与交付库成品的 SHA-256 一致。

在人像照片上验证了先裁剪、再放大、再跨脸颊向蓝色背景涂抹。1551 × 1552 的全尺寸输出中，脸颊和背景取样区的 RGB 平均绝对差分别为 43.05 和 0。旧多组草稿仍按普通笔迹读取，三张测试源图哈希一致。

前端生产构建、32 个文件的 262 项前端回归、62 项后端进阶与几何测试、Ruff 与 Git diff 检查通过。证据位于 `.agentwork/web-photo-auto-mask-20261130/`，包括 `auto-mask-result.json`、`pixel-result.json`、`automatic-edge.png` 和 `portrait-auto-mask.png`。

## 2026-11-30 · 全局辉光

- 在「效果」使用「辉光强度」，并在「辉光精调」调整半径、阈值和暖度。强度为 0%–100%，半径滑块为 0–100，亮度阈值为 40%–98%，暖度为 −100 至 +100。默认强度为 0%，半径 50，阈值 72%，暖度 0。
- 先完成已有调色，再按显示 sRGB 亮度以平滑过渡提取高光，保留光源颜色。将发光分量按面积汇总到最长边 384 的网格，用三轮可分离模糊生成光晕。半径随裁剪后画面尺寸换算。暖度只调整光晕的红蓝分量，效果按各通道余量叠加。曲线输入直方图和颜色取样仍读取其原有处理阶段。
- 预览和全尺寸输出的实现分别位于 `frontend/src/utils/highlightGlow.ts` 和 `backend/app/services/highlight_glow.py`。服务端按条带采样和写入全尺寸结果。辉光参数沿用 v3 JSON 草稿和成品快照，旧稿按默认值读取，无需数据库迁移。

### 辉光参数验收

Edge 在实际订单修图路由使用暖色亮灯和较暗的冷色灯做验证。半径 20 和 80 时，暖光右侧达到 3 个 RGB 平均码值增量的边界分别在横向 35.50% 和 40.19%。阈值由 72% 降到 40% 后，冷色灯附近的平均 RGB 增量为 [11.85, 14.79, 17.79]。暖度 +70 相比 −70 时，暖光取样区的红色和蓝色平均变化为 +7.12 和 −4.68 个 8 位码值。预览和全尺寸导出的远端暗部取样均与基准图一致。

### 保存与输出验收

半径 80 的本地与服务端预览在暖光取样区的 RGB 平均绝对差为 0.36。服务端预览和 1600 × 1000 全尺寸输出的可测光晕边界相差约图像宽度的 0.28%。最终暖度 +35 的下载文件与交付库成品 SHA-256 一致。同样的四个参数可复制到人像照片，原图对照、裁剪后 1551 × 1552 出图、撤销重做及刷新恢复通过，旧的画笔蒙版草稿可读取。测试原图 SHA-256 一致。

证据位于 `.agentwork/web-photo-glow-20261130/`，包括 `glow-result.json`、`pixel-result.json`、`glow-controls.png` 和 `portrait-glow.png`。测试订单无原图分析记录。
