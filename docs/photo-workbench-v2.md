# LensFlow Photo Workbench V2：实施与验收报告

日期：2026-10-27。范围：主项目摄影师修图工作台及私有成品保存。未修改首页粒子、全局设计令牌、微信/HarmonyOS 客户端、远程生产环境或冻结的历史 Staging 构建包。

## 交付结果

已实现连续滚轮缩放、带边界的拖拽平移、稳定的 SPA 切图工作区，以及服务器完整分辨率 JPEG 的私有交付库。原编辑路由保持 `/orders/:id/photos/:photoId/edit`；新增 `/orders/:id/delivery-library`。原本机 JPEG 导出保留在工具区折叠的“更多操作”内。

主独立演示副本已重新启动：`http://127.0.0.1:5173/orders/1/photos/1/edit?from=order`，API 为 `http://127.0.0.1:8000`。启动前自动备份到 `.demo/backups/20261027-154344-b969ce.sqlite`，只升级 `.demo/data/lensflow.sqlite` 至 `d0f2a4b6c878`。7 张原始照片的哈希、已有草稿内容及正式交付数量在升级前后保持一致。主副本交付库初始为空；测试生成的 V1–V4 留在另一份隔离数据中，未回写主副本。

## 视口、切图与草稿

1. `ViewportCamera` 维护独立 `scale / translateX / translateY`，通过外部 store 与 requestAnimationFrame 合并更新。滚轮归一化 pixel/line/page（line=16px，page=视口高度），单次幅度限 ±600px，再使用 `scale *= exp(-deltaPixels * 0.0015)`。最大 800%，最小取 25% 与 fit/4 的较小值，便于窄屏看完整张照片。
2. 锚点公式：`newX = mouseX - (mouseX - oldX) * newScale / oldScale`，Y 同理。仅到达缩放/平移边界时允许约束锚点。照片较小时居中，放大后以 12px 内边距限制平移；四角都可到达。100% 按规范化原图尺寸计算显示比例；“适应视口”和双击可复位。
3. 使用 Pointer Events + Pointer Capture。pointerup/cancel/lostcapture、窗口失焦和卸载均释放状态；禁止原生图片拖动和文字选择。裁剪激活时停用普通平移，裁剪控制点按缩放反算为屏幕上的 24px，保留原裁剪、旋转、翻转与退出保护。单指/双指代码仅作用于视口，未禁止整页 touch-action；实机双指手势仍未验证。
4. 根因是照片加载条件曾替换整个工作区、按照片重建外围组件，以及照片切换时缩略图 Link 暂时卸载，造成焦点和滚动容器重置。现在订单 shell、中央视口、导航和侧栏常驻，仅更新照片资源、参数及照片专属工具历史。缩略图只在订单首次就绪时解锁，不随每次切图卸载；使用 SPA Link 与 `preventScrollReset`。未增加 scrollTo 补丁。
5. 桌面布局为 `200px | minmax(0,1fr) | 260px`，视口高度由可用屏幕决定；两侧独立滚动。窄屏使用横向缩略图和画布下方工具。仅在桌面编辑页隐藏工作区页脚，避免额外整页滚动；未改全局 Layout。
6. 基图加载、解码、服务端校对以照片身份/请求生命周期校验，迟到响应被取消或忽略，Bitmap/Blob URL 正确释放。元数据权限未确认时不启动像素请求。预览计算遇 429 最多重试 3 次（200/400/800ms）；持久化写请求不做该自动重试。
7. 草稿自动保存、CAS409、撤销重做和 UnsavedChangesGuard 保留。保存成品前 `ensureSaved()` 等待当前参数获得服务端确认 revision/hash；失败、冲突或超时不继续保存成品。Zoom/Pan 与侧栏滚动不进入编辑参数，不触发 dirty、草稿保存或后端重渲染。

## 模型、存储与业务边界

现有 `Delivery` 表示正式 ZIP 交付，会推进订单状态；`RetouchVersion` 服务修图任务及客户审阅；二者均不适合自动保存摄影师的私有中间成品。本轮增加独立但关联现有 Order、Photo、User 的 `PhotoRendition`，不重写上述模型，不改变 Booking/CAS/Delivery/MediaGrant 规则。

每条记录保存：订单、照片、创建者、请求 UUID、草稿 revision、参数快照、原图 SHA256、每照片版本号、真实处理状态、租约及 fencing token、私有文件 key、成品 SHA256、字节数、宽高、MIME、创建/更新时间与失败代码。客户端不能传存储路径或替代参数快照。

保存状态：`queued → generating → storing → ready`，异常进入 `failed`。使用既有 Pillow/NumPy `edited_jpeg`，继承现有曝光/对比度/饱和度、几何、EXIF/ICC 处理规则；没有修改像素算法。同步后台任务在 FastAPI 线程池执行。复用有界图像处理槽；成品任务最多等待 5 秒，其他预览维持既有快速 429 行为。输出安全上限 128MiB。

本地存储文件位于配置的 `STORAGE_LOCAL_PATH` 下，服务器生成 `rendition-<32位随机hex>.jpg`。先提交文件 key 日志，再以 `xb` 排他写入并 flush/fsync，最后提交 ready；不覆盖原图或历史成品，不更新 `Photo.storage_key`。失败会清理本次拥有的 key；清理不成功则保留日志供恢复；最终提交应答丢失时先查询 ready，不能误删已提交文件。进程崩溃后租约 300 秒到期，可从交付库显式恢复，同一记录使用新 fencing token，旧任务无法覆盖新结果。

三个唯一约束控制重复请求、同一原图/草稿快照重复成品，以及每照片版本号。照片行锁协调并发预留与原片删除；已有成品历史的原片拒绝删除，以保护非破坏性来源。Alembic upgrade 新建一张表；downgrade 只允许空表，存在历史时明确拒绝丢失记录。

私有成品读取仍需 JWT、photographer 身份和订单归属，验证照片属于该订单；客户不能读取这些未发布成品。文件通过认证流读取，校验 SHA/长度，使用 `private, no-store, max-age=0` 和 inline JPEG，最多两个并行内容读取。URL 无 JWT/MediaGrant，不公开媒体目录。OBS 的私有二进制读取及条件写入尚未实现，本功能当前支持并验证 LocalStorage；其他 provider 缺少能力时明确失败。

## API 契约

全部路径带 `/api/v1` 前缀，使用现有认证 Axios 和 `Authorization: Bearer <JWT>`。所有接口要求当前订单摄影师，恢复额外要求快照创建者本人。

| 方法与路径 | 输入 | 成功响应 |
| --- | --- | --- |
| POST `/orders/{order_id}/photos/{photo_id}/renditions` | `request_id` UUIDv4、`expected_revision`、`expected_source_sha256` | 202 已预留/处理中；200 已有 ready；返回版本记录 |
| GET `/orders/{order_id}/renditions` | 可选 `photo_id`、`after`；`limit` 默认50、最大100 | 200，按 id 降序的版本数组；小于 after 的 keyset 分页 |
| GET `/orders/{order_id}/renditions/{rid}` | 无请求体 | 200 版本及真实状态 |
| POST `/orders/{order_id}/renditions/{rid}/retry` | 该记录的 `expected_revision`、`expected_source_sha256` | 202 同一快照恢复/仍在处理；200 已 ready |
| GET `/orders/{order_id}/renditions/{rid}/content` | 无请求体 | 200 认证 JPEG 流，inline，附长度和 `X-Content-SHA256` |

保存示例（revision/hash 先从已确认草稿获取，不照抄示例值）：

```json
{
  "request_id": "e650f3a4-e8a7-4b16-a284-ea06c093236a",
  "expected_revision": 17,
  "expected_source_sha256": "<当前已确认草稿中的64位SHA256>"
}
```

响应记录示意：

```json
{
  "id": 1,
  "order_id": 1,
  "photo_id": 1,
  "version_no": 1,
  "draft_revision": 17,
  "parameters": { "schema_version": 1, "exposure_ev": 0.1, "contrast": 0, "saturation": 0 },
  "source_sha256": "<64位原图SHA256>",
  "state": "queued",
  "sha256": null,
  "size_bytes": null,
  "width": null,
  "height": null,
  "mime": "image/jpeg",
  "failure_code": null,
  "created_at": "2026-10-27T07:09:25Z",
  "updated_at": "2026-10-27T07:09:25Z"
}
```

这是字段示意，真实 schema_version=1/2 与参数来自保存的快照。ready 后才填成品信息，不返回内部 storage_key。失败按现有 AppException envelope 返回 code/message/detail；后台失败在记录 failure_code 中反馈，不伪报成功。401 未认证、403 角色/权限、404 不存在或订单不匹配、409 CAS/原片变化/幂等冲突/未就绪、422 非法请求、429 读取/图像资源繁忙、503 存储或完整性异常。重试恢复不使用当前草稿覆盖历史参数。

## 已执行的验收

### 自动化

命令均在真实项目依赖中执行；后端使用 `.agentwork/design-system/p5-venv/Scripts/python.exe`，pytest fixture 使用临时数据库/上传目录并隔离通知和后台会话。

| 命令 | 结果 | 证据 |
| --- | --- | --- |
| `npx tsc -b` | 通过 | 随后 build 再次执行 TypeScript |
| `npm run build` | 通过 | `artifacts/workbench-v2/build.log` |
| `npm run lint` | exit0，无错误，4条既有警告 | `artifacts/workbench-v2/lint.log` |
| `npx vitest run` | 63文件，384测试通过 | `artifacts/workbench-v2/vitest-final.log` |
| `pytest tests --ignore=tests/postgres -q` | 703通过、1跳过、34警告，714.61s | `artifacts/workbench-v2/pytest.log` |
| 最终图像/草稿/成品/迁移定向复核 | 95通过、7警告，108.46s | `artifacts/workbench-v2/pytest-final-image.log` |
| 新增模型/Schema/API/服务/迁移/测试7文件 `ruff check` | 通过 | 实际命令 exit0 |

全量后端回归在最终历史快照恢复补充之前执行；最终新增恢复功能另由 95 项定向测试覆盖，不将旧的703项冒充最终再次全量执行。最终定向命令：

```powershell
$env:PYTHONPATH='C:\Users\Chase\Desktop\LensFlow;C:\Users\Chase\Desktop\LensFlow\backend'
# 在 backend 下，使用上述工作虚拟环境
python -m pytest tests/test_photo_renditions.py tests/test_rendition_migration.py tests/test_image_preview.py tests/test_image_export.py tests/test_photo_edit_draft.py -q
```

包含真实 JPEG 像素差异、原图哈希、权限、CAS、同快照去重、并发、半写入、清理失败、最终提交失败/应答丢失、过期租约 fencing、损坏文件拒绝、临时目录清理，以及 SQLite 实际 upgrade/downgrade/防历史丢失。PostgreSQL 仅离线 SQL 生成通过；未运行真实 PostgreSQL 集成套件。

Lint 警告来自既有 `AssetGrid.tsx`、`DarkroomVideoBackground.tsx`（2条）、`ParticlePortrait.tsx`。Vitest 中 jsdom 的 Canvas 未安装实现提示不是实际像素/浏览器验收依据；真实画布另在浏览器验证。后端警告为 TestClient/httpx 与 Alembic path_separator 弃用提示。

### 实际浏览器和 HTTP/存储

隔离副本：`.agentwork/workbench-v2-sak_3wgu/test.sqlite` 和其 `uploads/`，真实7张 JPEG，8059/5176 测试服务。仅该独立 wrapper 注入存储延迟/失败；生产源代码未加入故障开关。数据/证据保留，测试服务验收结束后停止。

| 场景 | 实测 |
| --- | --- |
| 原生滚轮 | 34.2%→84.0%→206.7%，scrollY不变；锚点误差x0.00126、y0.000244原图像素 |
| 原生拖拽 | 位移160×110px，松开后dragging=false；四角边界均能到达，无越界空画布 |
| 查看操作与后端 | wheel/pan前后GET基图、GET草稿、POST预览计数完全一致，没有新增请求 |
| 连续切图 | 1→2→3→1，scrollY约98.6667、缩略图scrollTop40、工具scrollTop120均保持；stage680×691.40625保持，含加载阶段 |
| 快速切图及前进后退 | URL与当前照片正确；额外HTML document请求为0；最终无旧图片/参数串写 |
| 裁剪 | 实际拖动24px控制点，普通平移没有抢占；未提交裁剪切图显示原有退出保护 |
| 100%/双击 | 100% transform.scale=1；双击回fit0.341667 |
| 响应式 | 1440/1280/390及浅深主题；1280侧栏200/260px；390页面宽375px、横向缩略图，无页面横向溢出 |
| 服务端成品 | 真实完整1920×1280 JPEG；V1为224012字节，文件与DB/API的SHA一致，原图未改 |
| 非伪修图 | V1与同几何零调整基准JPEG的RGB平均绝对变化约1.288/1.392/4.379 |
| 持久化/重复/授权 | 刷新后私有库仍可预览；重复请求同id；未认证401、客户403、错误订单404 |
| 非下载主流程 | 原生浏览器观察窗口未出现download事件；主操作请求renditions，不调用本机下载工具 |
| 存储失败 | 注入OSError，V2真实failed；恢复后同id/version成为ready，不创建额外版本 |
| 保存中切图 | V3生成时切至照片2，照片2参数仍0，显示自己的状态；旧任务完成属于照片1 |
| 历史版本恢复 | V4的r20曝光0.4失败后，当前草稿推进r21曝光0.5；实际点击交付库恢复同一V4，快照仍0.4、当前草稿仍0.5 |
| 业务隔离 | 4条ready成品；订单仍ANALYZING；Delivery=0、RetouchVersion=0；未向客户发布 |
| 控制台 | 最终主副本和隔离副本捕获的warn/error均为空 |

证据目录：`artifacts/workbench-v2/`。关键JSON：`wheel-browser.json`、`pan-corners.json`、`view-request-verification.json`、`switch-stability.json`、`rapid-back-forward.json`、`persistence-http-proof.json`、`historical-recovery.json`、`demo-restart-proof.json`、`console-final.json`。

截图：`01-desktop-dark.png`、`02-zoom-200.png`、`03-pan.png`、`04-saving.png`、`05-saved-v1.png`、`06-private-library.png`、`07-storage-failure.png`、`08-recovered-v2.png`、`09-crop-guard.png`、`10-desktop-light-1280.png`、`11-mobile-light.png`、`12-mobile-dark.png`、`13-historical-recovery-v4.png`、`14-main-demo-ready.png`。

## 本轮代码文件清单

以下是本轮实际新增或增量修改；工作区另有先前未提交的短信、微信、演示脚本和上一轮订单图库代码，未重置或提交。

### 前端

- `frontend/src/components/photo-editor/viewportTransform.ts`、`viewportTransform.test.ts`：视口数学和帧合并。
- `frontend/src/components/photo-editor/useViewportCamera.ts`：滚轮/指针/ResizeObserver生命周期。
- `frontend/src/components/photo-editor/PhotoViewport.tsx`、`PhotoViewport.test.tsx`：稳定视口、变换、裁剪兼容。
- `frontend/src/components/photo-editor/PhotoWorkbench.tsx`、`photo-editor.css`：固定工作区、顶部保存、独立侧栏、响应式。
- `frontend/src/components/photo-editor/DraftSession.ts`、`DraftSession.test.ts`：等待确认草稿的保存屏障。
- `frontend/src/components/photo-editor/SaveRenditionButton.tsx`、`SaveRenditionButton.test.tsx`：真实成品保存/轮询/错误状态。
- `frontend/src/components/photo-editor/previewRetry.ts`、`usePhotoResource.ts`、`usePhotoResource.test.ts`、`useServerPreview.ts`：有界预览重试、迟到响应和资源释放。
- `frontend/src/components/photo-editor/EditPanel.tsx`：草稿与成品文案。
- `frontend/src/components/order-photos/PhotoThumbnailSidebar.tsx`、`OrderPhotoThumbnail.tsx`、`useOrderPhotoResources.ts`：稳定Link、滚动保留及串行缩略图加载。
- `frontend/src/components/photo-library/ThumbnailPool.ts`：可配置并发，保留已有调用兼容。
- `frontend/src/pages/photographer/PhotoEditorPage.tsx`、`PhotoEditorPage.test.tsx`：常驻shell、元数据权限门控、切图路由。
- `frontend/src/api/photoRenditions.ts`：认证保存/列表/状态/内容/快照恢复及响应校验。
- `frontend/src/pages/photographer/DeliveryLibraryPage.tsx`、`DeliveryLibraryPage.test.tsx`：私有版本列表、受控预览与历史恢复。
- `frontend/src/App.tsx`：新增摄影师交付库路由。

### 后端

- `backend/app/models/photo_rendition.py`、`schemas/photo_rendition.py`、`services/photo_renditions.py`、`api/v1/photo_renditions.py`：模型、输入输出、可恢复生成流程与安全API。
- `backend/alembic/versions/d0f2a4b6c878_photo_renditions.py`：新增表及受保护降级。
- `backend/app/models/__init__.py`、`app/main.py`、`services/schema_readiness.py`：注册及schema门控。
- `backend/app/services/storage.py`：最小兼容的预留key排他写入能力。
- `backend/app/services/image_editor.py`：仅增加有界等待入场参数，像素算法不变。
- `backend/app/api/v1/photos.py`：有成品历史的来源保护与并发锁。
- `backend/tests/test_photo_renditions.py`、`test_rendition_migration.py`：新增测试。
- `backend/tests/test_wechat_auth.py`：仅把旧的head常量断言改为读取Alembic当前head，避免新增正规迁移使旧测试失效。

## 已知限制及 NOT_VERIFIED

- 真实PostgreSQL运行、并发与升级未在本轮执行，只有SQLite运行证据和PG离线DDL。不可据此部署生产。
- OBS私有二进制读取/条件写入未实现，当前本功能限LocalStorage；不会回退公开URL或假报成功。
- 后台生成采用现有进程的BackgroundTasks，不是独立持久队列。崩溃恢复依赖DB租约和显式重试，没有常驻自动扫描器；高负载可能真实失败，支持重试。
- 实机双指触摸、Safari/Firefox、千张图库及生产高并发性能未验证；本轮真实浏览器为桌面Chromium内核。
- 预览仍为现有最长边1024px的低分辨率来源。100%按原图几何尺寸定位，800%允许放大查看，但不能产生原图级细节；完整分辨率用于服务端成品生成。
- 本库是摄影师私有准备区，尚无把单个成品自动组装进正式Delivery ZIP的流程；正式发布继续遵守已有订单交付规则。
- 未执行远程发布、生产迁移或Git提交/push；已有未提交文件保留。

本轮到此停止，不自动扩展RAW、AI、批量成品队列或客户端交付流程。
