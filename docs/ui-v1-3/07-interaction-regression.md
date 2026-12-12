# 回归记录

日期：2026-10-29。前端目录执行。

## 实际执行

| 命令 | 结果 |
| --- | --- |
| `npx.cmd tsc -b` | 通过 |
| `npm.cmd run build` | 通过，TypeScript + Vite 生产构建 |
| `npm.cmd run lint` | 退出码 0，保留 4 项原有警告 |
| `npx.cmd vitest run --maxWorkers=2 --reporter=default --reporter=json --outputFile.json=../artifacts/ui-v1-3/vitest-results.json` | 66 文件，402 测试通过 |
| 编辑器、侧栏、页面及 Button 定向回归 | 13 文件，87 测试通过 |
| `npm.cmd run check:tokens` | 通过，115 theme 变量、121 utility 候选 |
| `npm.cmd run check:contrast` | 推荐普通文本 Token 配对满足 4.5:1；不代表页面视觉审计通过 |

完整结果位于 `../../artifacts/ui-v1-3/vitest-results.json` 和 `vitest-editor-results.json`。此前失败和修复记录见 `test-attempts.json`，没有删除或跳过失败测试。

Lint 原有警告为 DarkroomVideoBackground 两处 effect setState、AssetGrid 的虚拟列表编译兼容提示、ParticlePortrait 的 effect 依赖提示。上述文件本轮未改。Vitest 仍打印已有 Toast 的 act 提示、注册页 csstree 提示、SelectionPage 的模拟路由提示，以及一个页面模拟 Canvas 未实现提示；不能把这些称为真实浏览器 Console 结果。本轮改动的 PhotoEditorPage 测试已正确等待导航和异步响应。

## 保留功能的组件证据

- URL/订单隔离、拒绝越权元数据、晚到响应忽略、返回上下文、分页、未保存阻止切图、稳定 shell：PhotoEditorPage 12 项。
- 草稿加载、序列保存、CAS、源图冲突、离开处理：DraftSession 16 项。
- 成品保存快照、失败恢复、请求幂等与轮询：SaveRenditionButton 5 项。
- 缩放、适应、滚轮、平移及资源处理：PhotoViewport 8 项及 viewportTransform 5 项。
- 几何、裁剪、Action/Toggle/Mode 与历史：geometryControls 4 项、history 3 项。
- 缩略图状态与真实元数据关联：sidebarIndicators 6 项。

上述是 2026-10-29 执行的自动化组件/逻辑证据。2026-10-30 在控制器恢复后，另行完成了全部 15 项要求的真实浏览器交互；未将组件结果冒充浏览器结果。本次补验没有再修改实现代码，也没有重复运行无关后端测试。浏览器结果记录在 `browser-test-results.json`，操作数值在 `interaction-evidence.json`。

真实浏览器覆盖三张照片切换、曝光、撤销重做、旋转、翻转、裁剪进入/取消、滚轮、拖拽、适应视口、草稿保存、成品保存、返回订单和主题切换。补充验证了未保存裁剪离开保护、移动弹窗、工具独立滚动、交付库认证预览及重新进入后的草稿恢复。桌面及响应式验收页面的 Console warning/error 记录均为空，见 `console-results.json`。

## 数据隔离

使用 `.agentwork/ui-v1-3-50053d2d/test.sqlite` 与同目录 `uploads/`，源自独立演示副本的只读备份。测试后源演示数据库哈希与全部 7 个原始 JPEG 哈希保持一致；242 个受保护源文件指纹无变化。未对开发数据库执行迁移、清理或测试写入。

2026-10-30 已再次核对上述指纹，仍保持不变。本轮在隔离副本中实际生成照片 5 的 V1 成品，Pillow 确认是 1920×1280 JPEG，大小 280504 字节，文件哈希与数据库记录一致。正式 Delivery 数量仍为 0。详见 `browser-data-proof.json`。

本轮未修改后端，没有运行大规模后端或远端 PostgreSQL 审计。前端和后端只读健康检查、浏览器真实业务操作及生成文件的只读验证分别记录，未混为同一种证据。
