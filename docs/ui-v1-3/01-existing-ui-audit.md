# UI/UX v1.3：现状审计

日期：2026-10-29。范围为主站摄影师修图工作台。基线是本轮开始时的工作区文件，保留了用户原有未提交变更，并未以 Git HEAD 替代 v1.2。

## 结论与证据边界

已直接修改前端，完成类型、构建和组件回归。2026-10-29 浏览器工具初始化失败；**2026-10-30 重试恢复，已补齐真实浏览器视觉与交互验收**。原始源文件快照提供 Before，修改后的主项目前端提供 After，两者连接同一隔离后端和 JPEG。实际截图、视口测量和交互证据见 `artifacts/ui-v1-3/`，最终结论见 `08-final-visual-review.md`。

## 实施前发现

| 位置 | 代码证据 | 本轮处理 |
| --- | --- | --- |
| 顶部信息 | `PhotoWorkbench.tsx` 分开输出文件名、照片上下文、草稿和成品状态 | 合并成导航与身份、保存操作两块 |
| 几何工具 | `GeometryPanel.tsx` 的按钮混用 plain/gray，`workspace.css` 又把 gray 按钮背景与边框设为透明 | 使用统一 compact 按钮及克制的可见边框 |
| 历史操作 | `EditorAdjustments.tsx` 与调整区没有明确的独立组标题 | 保留历史逻辑，增加“历史操作”分组 |
| 基础调整 | `EditPanel.tsx` 使用浏览器默认 range 外观 | 统一轨道、thumb、数值与间距，保留原范围及手势 |
| 缩略图 | `PhotoThumbnailSidebar.tsx` 在每张图片后重复完整长文件名 | 显示照片序号，完整名称保留在 title 和链接可访问名称中 |
| 画布下方 | 缩放、提示、服务端同步信息分散 | 合并到画布下方单一 footer |
| 样式维护 | 编辑器样式同时位于 `workspace.css`、`photo-editor.css` | 将本轮工作台样式收拢到编辑器作用域，移除失用的 picker/sync/draft 规则 |

## 继续复用

- `PhotoEditorPage` 的 URL 身份、权限、返回来源和订单级稳定 shell。
- `useOrderPhotoResources`、`usePhotoVisibility`、`ThumbnailPool`、`OrderPhotoThumbnail` 的认证、缓存、懒加载、失败重试及资源释放。
- `useViewportCamera`、`viewportTransform`、`PhotoViewport` 的照片变换。
- `DraftSession`、`usePhotoDraft`、`useEditHistory`、`UnsavedChangesGuard`。
- `SaveRenditionButton` 的草稿确认、CAS、幂等请求、成品轮询及真实成功/失败判断。
- 原有 `Button`、`Spinner`、设计 Token 和主题作用域。

项目没有可复用的统一 Icon、Slider、Tooltip 组件。本轮仅在现有 UI 目录添加装饰性 SVG Icon，以及 Button 的可选 compact 密度；range 仍为原生输入，提示使用 title，没有安装图标或编辑器框架。

本轮未改后端、API、数据库、首页粒子、全局 Token 或其他客户端。详细变更文件和隔离指纹见 `../../artifacts/ui-v1-3/isolation-proof.json`。
