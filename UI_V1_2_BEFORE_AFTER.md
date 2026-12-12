# LensFlow UI/UX v1.2 — 改造前后与验收

2026-10-27。已直接修改主仓库前端；复用已有 PhotoRendition、私有媒体、草稿与正式 Delivery。仅补充一个只读的摄影师交付库汇总 API，无新增表或迁移。

## 改造前后

| 修改前的问题 | 修改后行为 | 实际证据（artifacts/ui-v1-2/） |
| --- | --- | --- |
| 页面、侧栏、图库、弹窗显示不同滚动条 | 单一 scrollbars.css 隐藏轨道，不改变 overflow 或滚动事件 | page-scroll-browser.json、sidebar-scroll-browser.json、grid-scroll-browser.json、modal-scroll-browser.json |
| 交付库主要从修图页进入 | 摄影师主导航统一为“工作台 / 订单 / 交付库”；订单详情及编辑器均可定位当前订单 | after-dashboard-dark-1440.png、after-order-dark-1440.png |
| 无全局成品视图 | /delivery-library 汇总真实、当前有权访问的成品；订单选择器进入既有 /orders/:id/delivery-library | after-library-light-1280.png、backend-tests.log |
| 空交付库没有明确下一步 | 显示真实空状态，可选择订单或开始修图；不把草稿当成品 | library-empty-global.png |
| 成品版本信息堆叠，SHA长期占据主界面 | 订单、照片、版本、状态及时间优先；技术信息收进“版本信息”，仍可访问 | after-library-light-1280.png、after-library-light-390.png |
| 正式交付无法直接选择平台成品 | 仅“待交付”的正式交付页可选一个已保存 JPEG；确认后调用原 uploadDelivery；取消不发布 | formal-delivery-confirmation.png、formal-delivery-complete.png、formal-delivery-http-proof.json |
| 订单阶段被粗略映射成通用徽章文案 | 使用统一、准确的阶段文案；待交付不再显示成已确认；订单列表不重复徽章和状态 | after-orders-light-1280.png、status-delivery-tests.log |
| 编辑器缩放滑块占据工具条 | 完全移除缩放 range，改为减号 / 实时百分比（点击100%） / 加号 / 适应视口 | before-editor-dark-1440.png、after-editor-dark-1440.png、zoom-pan-browser.json |
| 工作区标题、说明和工具卡片层层叠加 | 减少标题留白、边框与重复说明；保存与草稿状态集中，右侧按工具分组 | 同尺寸1440暗色工作台前后截图 |
| 订单上传下方有装饰性标题和大入口区域 | 上传 → 进入修图 / 查看交付库 → 图库与真实AI分析；文件名省略、低风险用文字 | before-order-dark-1440.png、after-order-dark-1440.png、after-order-light-390.png |
| 专业图库索引、关键词、批量描述占据大量首屏 | 高级条件可展开；批量工具收起，选择照片后展开；功能和筛选条件保留 | after-catalog-light-390.png |
| 长文件名挤出手机弹窗关闭按钮 | 标题省略并保留完整title，关闭按钮不收缩；长内容独立滚动且可键盘聚焦 | modal-light-390.png、modal-scroll-browser.json、Modal测试 |

## 实际浏览器结论

- 真实加减按钮：34.2% → 42.7% → 34.2%；真实滚轮：34.2% → 84.0% → 206.7%；拖拽位移130×80px，100%与适应视口正常。以上操作没有新增基图、草稿或服务端预览请求，页面scrollY不变。
- 真实鼠标切图1→2→3→1：画布680×535.40625保持，页面scrollY=0、缩略图scrollTop=32、工具scrollTop≈13.3333均保持。以 native-switch-stability-browser.json 为依据；自动化定位器另一次点击自带滚入视野行为，不作为侧栏滚动保持证据。
- 页面滚轮、Home/PageDown、侧栏滚轮及Home/End、图库PageDown、手机横向缩略图、长弹窗滚轮/PageDown均实际执行。弹窗滚动时背景页面位置不变，关闭按钮在390px视口内。
- 1440、1280、390视口及浅深主题均检查；页面宽度未超过视口。编辑器保留中性画布、独立侧栏和窄屏横向照片带。
- 在独立副本真实保存两条成品，刷新后可预览；保存本身生成的正式Delivery数量为0。仅对隔离订单998确认正式交付后创建1条Delivery，文件SHA与所选成品一致；订单1仍ANALYZING。
- 客户访问全局私有库/私有成品为403；已正式交付的文件可认证读取；未认证全局访问为401。
- 最终新会话与隔离副本的Console warn/error均为空。开发中新样式文件尚未写入时产生的3条HMR重载错误单独保留在console-final.json，不作为最终运行错误，也未删除历史日志。

## 自动化与隔离

| 命令 | 最终结果 |
| --- | --- |
| npx tsc -b | 通过 |
| npm run build | 通过，build.log |
| npm run lint | exit0，无错误；4条既有警告，lint.log |
| npx vitest run | 65文件、394测试通过，vitest.log |
| python -m pytest tests/test_photo_renditions.py tests/test_deliveries.py -q | 32通过，backend-tests.log |
| Ruff（本轮2个后端文件） | 通过 |

后端使用工作虚拟环境 `.agentwork/design-system/p5-venv/Scripts/python.exe`。pytest fixture强制临时SQLite/上传目录并校验开发目录未变化；真实UI写入仅发生于 `.agentwork/ui-v1-2-2da04221/test.sqlite` 及其uploads，短信、微信、外发通知关闭。主演示副本重启后只读核验，新汇总接口200；其数据库文件哈希和原始媒体哈希均与本轮开始时一致（isolation-proof.json）。测试成品/正式交付没有回写主演示数据。

主演示继续运行在5173/8000；隔离验收服务5176/8059已停止，数据与证据保留。当前分支仍为design-system，未提交或推送。

## 文件清单

- 统一外观与导航：frontend/src/scrollbars.css（新增）、index.css、components/workspace.css（新增）、components/Layout.tsx、Layout.test.tsx（新增）、App.tsx。
- 页面：pages/photographer/DashboardPage.tsx、OrdersPage.tsx及测试、OrderDetailPage.tsx、PhotoLibraryPage.tsx、DeliveryLibraryPage.tsx及测试；pages/client/DeliveryPage.tsx；pages/DesignSystemMigration.test.tsx。
- 交付复用：api/photoRenditions.ts；components/delivery-library/RenditionPreview.tsx、DeliveryRenditionPicker.tsx及测试（新增）。
- 工作台：components/photo-editor/PhotoViewport.tsx及测试、PhotoWorkbench.tsx、photo-editor.css、DraftStatus.tsx、SaveRenditionButton.tsx、EditPanel.tsx、GeometryPanel.tsx。
- 订单照片：components/order-photos/PhotoThumbnailSidebar.tsx、OrderPhotoManager.tsx、PhotoAnalysisSummary.tsx。
- 通用弹窗：components/ui/Modal.tsx及测试。状态文案：utils/orderStatus.ts（新增）。以上前端路径均相对于frontend/src。
- 后端：backend/app/api/v1/photo_renditions.py、backend/tests/test_photo_renditions.py；只增加GET /api/v1/renditions及其归属/分页测试。

## 仍未验证与边界

真实浏览器为Chromium内核；Firefox/Safari、物理触控板、实机触屏及屏幕阅读器未验证。未逐一手工操作所有次要业务路由。真实PostgreSQL/OBS、千张图库及生产高并发未在本轮验证；既有LocalStorage与BackgroundTasks限制延续。正式交付复用现有单文件接口，当前从库选择一个JPEG，未新增批量ZIP功能。预览仍为既有1024px来源，成品为服务端全尺寸。

未修改首页粒子、全局设计令牌、微信/HarmonyOS客户端、远程服务器、冻结Staging包、原业务数据库；未执行Git提交或推送，既有未提交改动保留。

## 同尺寸截图

工作台改造前：

![改造前工作台](C:/Users/Chase/Desktop/LensFlow/artifacts/ui-v1-2/before-editor-dark-1440.png)

工作台改造后：

![改造后工作台](C:/Users/Chase/Desktop/LensFlow/artifacts/ui-v1-2/after-editor-dark-1440.png)

订单详情前后另见before-order-dark-1440.png、after-order-dark-1440.png；工作台首页前后另见before-dashboard-dark-1440.png、after-dashboard-dark-1440.png，均为1440×1000暗色实际截图。
