# LensFlow 紧急恢复验收记录

日期：2026-11-07。目标源码：`C:\Users\Chase\Desktop\LensFlow`。本轮为局部恢复，未进行新一轮视觉重构。

| 标记 | 结论与范围 |
| --- | --- |
| `SOURCE_PROTECTED` | 本轮开始记录的 765 个源码文件全部存在；仅 11 个预先快照的目标文件发生变化，另新增 2 个辅助／测试文件。原有 Git 状态条目没有消失；分支、HEAD、worktree 列表及空暂存区未变化。 |
| `PATCH_APPLIED` | Orders 列对齐、按钮宽度、私有封面、现有菜单／选择器、真实修图入口和返回上下文已修复。 |
| `BUILD_VERIFIED` | TypeScript 与 Vite 构建通过；9 个定向 Vitest 文件共 148 项通过；后端租户授权测试 35 项通过。 |
| `BROWSER_VERIFIED` | 实际 Vite 应用通过 1440／1280／390px、浅／深色检查，完成搜索、筛选、排序、菜单键盘、真实编辑器及返回链路验收。 |
| `BUSINESS_VERIFIED` | 仅限本地隔离合成数据：实际登录、本人 NULL-company 历史订单授权、私有封面／预览、草稿保存回读及外部归属对象拒绝已验证。 |
| `NOT_VERIFIED` | 云端真实业务、用户本人当前会话、生产发布、真实短信／微信／OBS／PostgreSQL、完整上传分析流水线，以及 ESLint 未验证。 |

## A. 现场保护与 Claude 调查

主树仍在 `design-system`，HEAD 为 `02eeb17bf3e7c35be9486bf84e0d854098450e81`。开始时 `git status --porcelain=v1 --untracked-files=all` 有 2,856 条记录，包含既有代码、材料与验收产物，不能等同于 2,856 个本轮改动。没有执行 reset、clean、stash、merge、cherry-pick、rebase、切换分支、commit 或 push。

Claude 工作树仍在 `.claude/worktrees/loving-wiles-62e7ad`，分支 `claude/loving-wiles-62e7ad`，HEAD 为 `75e4a6cf57a86f0cf22a6556d2a3c0b5123fa4dc`。该提交涉及的 12 个 Orders／控件／phase3 文件，在本轮修复前均与主树逐字节相同；这些版本确实已进入主树。最后再次核对，这 12 个 Claude 文件没有被本轮改写。其未跟踪原型和材料也保留。

可验证的更早局部备份 `OrdersPage.tsx.backup`、`.backup.20261107_090057`、`.original`、`.new` 仍在。旧版包含搜索、筛选、排序、渐进加载、权限与返回上下文，未包含当前封面结构；本轮保留这些业务能力并修复现有封面实现，没有整文件回退到旧备份。现有证据不能完整重建 Claude 操作前所有未提交内容，因此不能断言历史覆盖完全不存在或所有旧成果均已恢复。

修改前恢复目录：`C:\Users\Chase\LensFlow-Recovery\20261107-emergency`。其中 `before/` 为目标文件原副本，`target-manifest.json` 为哈希清单，`before-targets.patch` 为当时目标文件相对 Git 的差异，`baseline.json` 保存开始时分支、HEAD、状态、worktree 列表和源码哈希。所有目标副本哈希已复核。未复制客户照片、数据库或真实凭据作为快照。

本轮过程中另外记录了原数据／媒体 17 个文件的哈希，并在服务恢复后再次比对，全部一致。该数据检查点建立于恢复过程中，不能当作本轮开始前的完整数据快照。详见 [源码审计](emergency-recovery-evidence/source-audit.json) 与 [服务恢复检查](emergency-recovery-evidence/runtime-restored.json)。

## B. 故障根因与修复

| 故障 | 根因 | 修复结果 |
| --- | --- | --- |
| 表头“操作”换到第二行 | 表头有 7 个元素，仍沿用 6 列；带封面的行另用 7 列。 | 表头和行共用 Orders 局部 7 列定义；1440／1280px 各列起点对齐。 |
| 主按钮几乎一字一行 | 操作列不足，旧换行规则允许按钮文字任意折行。 | 桌面操作列 220px，按钮不收缩、文字不换行；窄屏重排，390px 无横向溢出。 |
| 菜单裁切 | 绝对定位菜单被订单容器 `overflow:hidden` 裁切，单纯提高 z-index 无效。 | 修复原 DropdownMenu／Select，使用 Portal 和固定定位，按空间上下翻转；保留现有主题，并防止 Portal 容器增加整页空白。 |
| 封面停在加载状态 | `loadCatalog` 的参数位置错误，且读取不存在的 `.photos`，实际返回 `.items`；未复用现有资源调度。 | 复用元数据队列、可见性观察、ThumbnailPool 和 useThumbnail；正确传入 cursor／signal，校验照片归属和重复 ID，明确区分加载、空、403、错误、成功并提供重试。 |
| 主操作／菜单失效 | 使用不存在的 `/photos/editor?order=…`、`/analysis/:id` 等路径，并未按真实授权和照片状态分流。 | 有写权限且活动订单有照片时优先进入现有 `/orders/:id/photos/:photoId/edit`；空照片按阶段提供上传；只读账户进入订单并解释权限；其他菜单指向现有订单路由。 |
| 返回列表丢失上下文 | 编辑器只读取临时会话上下文；图库查询参数另有严格筛选校验。 | 编辑器复用现有 `orderReturn` 校验显式返回路径；图库使用裸 `/orders/:id/library` 并沿用已有会话上下文，保留列表查询和位置。 |

前端 `hasOrderWriteAccess`、BusinessRoute，后端 `authorize_business` 与 Photo→Order 逐对象授权保持原实现。无有效公司但明确拥有本人 NULL-company 订单的摄影师依照既有规则可编辑；公司 staff 只保留读取入口。没有通过隐藏后端校验来显示修图按钮。

## C. 本轮代码变更

以下路径均相对主仓库，完整差异使用修改前副本生成，**不是把用户之前的未提交工作计入本轮补丁**：[recovery.patch](emergency-recovery-evidence/recovery.patch)。

| 文件 | 本轮修改 |
| --- | --- |
| `frontend/src/pages/photographer/OrdersPage.tsx` | 封面 API／状态／重试、权限一致性、真实路由、上下文与表头 class；取消该页的 phase3 CSS 导入。 |
| `frontend/src/components/workspace/pro-workspace.css` | Orders 7 列对齐、操作列保护与窄屏布局；移除重复的封面行列定义。 |
| `frontend/src/components/controls/DropdownMenu.tsx`、`DropdownMenu.css` | 修复原菜单浮层、碰撞定位、方向键／Home／End、Escape 与焦点恢复。 |
| `frontend/src/components/controls/Select.tsx`、`Select.css` | 修复原选择器浮层、combobox／listbox 语义、键盘和禁用项。 |
| `frontend/src/components/controls/controls.css` | Portal 主题容器定位及指针规则。 |
| `frontend/src/pages/photographer/PhotoEditorPage.tsx` | 使用已有返回地址校验，保留原编辑器。 |
| `frontend/src/pages/photographer/UnifiedPhotoWorkspace.tsx` | 未挂载的原型存在错误 API 类型并阻断构建；改为导向现有受保护订单图库的兼容导出。原型原文已存外部快照；没有新挂载假编辑器。 |
| `frontend/src/pages/photographer/OrdersPage.test.tsx`、`PhotoEditorPage.test.tsx` | 更新封面／权限／路由／错误重试／返回上下文回归。 |
| **新增** `frontend/src/components/controls/useControlPopover.ts` | 原菜单和选择器共用的小型定位辅助函数。 |
| **新增** `frontend/src/components/controls/controls.test.tsx` | 键盘、禁用项、Escape、Tab 和外部关闭测试。 |

复用了现有 Layout、工作区、业务导航、媒体资源池和成熟 PhotoEditorPage→PhotoWorkbench。App、Layout、LandingPage、品牌粒子与鼠标光晕实现、编辑器引擎、后端源文件均未被本轮修改。phase3 文件本身保留。未新增设计 Token 系统、平行页面或静态验收工程。

## D. 验收与运行交付

实际浏览器使用当前主树 Vite 源码；验收后端使用仓库外新建的 SQLite／uploads，仅含仓库 JPEG 测试样本和合成账户／订单，未连接真实公司数据。浏览器交互通过现有自动化工具完成，没有安装大型测试依赖。

| 检查 | 结果／证据 |
| --- | --- |
| TypeScript + Vite | `npm run build` 通过：[构建日志](emergency-recovery-evidence/build.log)。 |
| 定向 Vitest | 9 文件、148 项通过，覆盖 Orders、PhotoEditorPage、控件、OrderWorkItem、元数据队列、ThumbnailPool、BusinessRoute、业务访问及导航：[测试日志](emergency-recovery-evidence/vitest.log)。 |
| 后端授权 | `tests/test_company_tenancy.py` 35 项通过，有 1 个既有 Starlette/httpx 弃用警告：[日志](emergency-recovery-evidence/backend-tests.log)。 |
| Lint | `npm run lint` 使用 **Oxlint**，退出 0，6 个既有警告位于 DarkroomVideoBackground／Checkbox／AssetGrid／ParticlePortrait：[日志](emergency-recovery-evidence/lint.log)。当前项目没有安装／配置 ESLint，故 ESLint 单列 `NOT_VERIFIED`。 |
| 布局与主题 | 1440／1280／390px，浅／深色共 6 组截图；桌面表头同行且列对齐，按钮水平，窄屏无横向溢出：[尺寸数据](emergency-recovery-evidence/browser-layout.json)。 |
| 实际交互 | 搜索 `801`、待交付筛选、键盘排序；菜单底部向上翻转、Home／End／Escape 与焦点恢复；真实鼠标交互触发既有光晕 `data-cursor-glow=active`。 |
| 编辑器与返回 | 点击进入真实 PhotoWorkbench，受保护预览加载，缩放 100%→125%；从 `/orders?sort=id_asc&q=801` 进入编辑器，再返回订单和原查询列表成功。 |
| 图库／分析／交付 | 图库读取真实合成照片并返回原订单；分析页面显示现有分析器计算的样本结果；交付页挂载到现有确认流程，未发布任何交付。 |
| 隔离 API | 实际登录、本人历史订单目录／封面／预览 200；草稿 PUT 后 GET 回读一致；其他归属订单／照片 403；匿名私有封面 401：[API 记录](emergency-recovery-evidence/api-checks.json)。 |
| 最终控制台 | 新建浏览器会话复测后无 warning／error：[记录](emergency-recovery-evidence/browser-console-final.json)。修改期间旧会话曾有 HMR effect 依赖长度提示，最终新会话未复现。 |

截图：[1440 深色](emergency-recovery-evidence/orders-1440-dark.jpg) · [1280 深色](emergency-recovery-evidence/orders-1280-dark.jpg) · [390 深色](emergency-recovery-evidence/orders-390-dark.jpg) · [1440 浅色](emergency-recovery-evidence/orders-1440-light.jpg) · [1280 浅色](emergency-recovery-evidence/orders-1280-light.jpg) · [390 浅色](emergency-recovery-evidence/orders-390-light.jpg) · [菜单](emergency-recovery-evidence/orders-menu-light.jpg) · [真实编辑器](emergency-recovery-evidence/editor-real.jpg) · [图库](emergency-recovery-evidence/library-real.jpg) · [分析](emergency-recovery-evidence/analysis-real.jpg)。截图均为隔离测试数据。未保存完整修改前截图，不将修复后截图冒充前后对照。

分析样本最初没有结果，接口返回 404，页面显示可重试错误。随后只在隔离数据库中保存了现有分析器对仓库样本的计算结果，实际页面读取成功；这验证页面和结果读取，不代表完整上传后台分析流水线或云端 AI 服务已验收。

验收结束后，已根据命令行、父进程和监听归属停止本轮隔离服务，退出合成测试账户，并恢复原有 `.demo` 环境：

- 前端 `http://127.0.0.1:5173`，配置 `.demo/runtime/vite.config.mjs`，读取主树 `frontend` 源码；后端 `http://127.0.0.1:8000`。
- 直接复用已有 `.demo` 环境函数启动 Uvicorn；**未执行迁移、seed 或数据库复制**。`/health`、`/ready` 及前端均返回 200。
- 原 `.demo` 数据库仍为 `f2b4c6d8e090`，有 1 个订单、7 张照片；检查点 17 个原数据／媒体文件哈希无变化。
- 浏览器恢复默认尺寸，停留在可用登录页。运行记录位于外部恢复目录 `restored-processes.json`，服务日志为 `restored-frontend.log`、`restored-backend.log`。

本轮完成的是局部源码修复、实际浏览器交互及有界本地业务验证。没有验证用户本人生产会话、云端业务、生产发布或真实外部集成，也未改动 ECS、PostgreSQL、SMS／Auth 源码、微信或 HarmonyOS。
