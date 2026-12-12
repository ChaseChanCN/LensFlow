# LF-041 双仓库基线冻结与公共后端差异审计

审计日期：2026-11-19，Asia/Shanghai。任务：只读分析与新建审计文档。状态：**LF041_AUDIT_COMPLETE**。发布结论：**NO_GO**；LF-042 具备开始代码评审与补齐安全设计的输入条件，尚不具备宣布修复验收完成的条件。

## 1. 执行摘要与特殊来源说明

主项目是公共后端唯一权威基线。微信仓库是客户端及增量候选来源，其原始 backend 缺少主项目的可信手机号、公司租户、会话撤销、持续认证等基础，不可整树覆盖。

**必须先说明：正式任务原文到达前，上一阶段按“L041＋真实数据开发”的简写提前实施了后端合流、修图确认修改及客户端数据源保护。**这些行为不是本次 LF-041 的只读步骤，不得重新包装成审计结果或未修改的历史 f3 源码。现在冻结的是包含这些改动的真实工作树；没有擅自回滚或重复移植。前置修改、改前哈希、副本位置及已有测试记录见 [来源清单](lf041-evidence/pre-audit-development-provenance.json)。本次从正式原文读取之后只新增审计文件，未继续修改产品源码。

关键结论：

1. 应保留主项目的认证、权限、租户和迁移完整历史，只审查必要增量。多数新能力已经在当前本地主项目中，不能按旧报告再复制一遍。
2. 当前主项目旧 `confirm-retouch` 已要求版本集合；微信原始后端仍无版本集合。**但主项目通用订单状态入口仍能绕过修图版本确认**，因此此前补丁不足以关闭 LF-042。
3. 同名 `g1d5e8b2c901` 在两仓库具有不同父节点；主项目为 f3，微信为 f7。二者不能互换。主项目当前迁移图静态完整，不等于任何数据库已迁移。
4. 最新小程序配置是 production/useMock=false。真实数据发布问题主要是新增服务端契约、迁移和设备私有媒体准入尚未配套验收，不能简单描述成“把 Mock 开关关掉就能发布”。
5. 已发布旧微信版本及其包摘要没有得到证据绑定。现有报告明确至少部分为开发预览，因此旧正式客户端兼容性只能给条件性结论。

## 2. 双仓库真实基线

冻结时间：`2026-11-19T22:02:44.330325+08:00`。记录时点以后审计文件数量增加属于预期，不改变被冻结的产品源码清单。

| 项目 | 主项目 canonical | 微信 candidate |
|---|---|---|
| 路径 | `C:/Users/Chase/Desktop/LensFlow` | `C:/Users/Chase/Desktop/LensFlow-Wechat` |
| 当前分支 | `design-system` | `dev/wechat` |
| HEAD | `02eeb17bf3e7c35be9486bf84e0d854098450e81` | `b878566ca5a6b103200ab8d0201cc389c25fc010` |
| 当前工作树 | dirty | dirty |
| `status -uall` 条目 | 3820 | 3804 |
| 源码采集文件数 | 569 | 493 |
| 静态挂载路由 | 127，方法＋路径无重复 | 88，方法＋路径无重复 |
| 迁移文件定义数 | 14 | 8 |
| 静态 migration head | g1d5e8b2c901 | g1d5e8b2c901，父链不同 |

status 数量包含全部未跟踪文件，不是改动功能数量或本次工作量。两仓库暂存 diff 均为空。完整最近五次提交、tracked changed、未跟踪源码、Git top-level/Git directory、目录及清单摘要见 [repository-baselines.json](lf041-evidence/repository-baselines.json)。原始证据保留 `canonical/candidate-git-status.txt`、`*-tracked.diff`、`*-staged.diff`；环境值及二进制媒体不写入 tracked diff 证据，排除口径已记录。

主项目发现嵌套工作树 `.claude/worktrees/loving-wiles-62e7ad/.git`。它不构成本次公共后端权威源，也不参与主项目源码比较；没有操作、覆盖或清理。微信主目录未发现同口径嵌套仓库。采集器显式跳过 node_modules、venv、媒体、构建产物等目录，嵌套检测的排除目录见脚本，不宣称对所有缓存/产物内隐藏仓库做穷尽检查。

必须分开阅读：

- **Git HEAD**：较早已提交版本；大量重要后续源码尚未提交。
- **实际工作树**：本次哈希冻结的当前实现，含正式 LF-041 原文到达前的提前开发。
- **历史部署版本**：由本地回执和封存源码证明的历史状态；不是今天的服务器核验。

依赖：两端 backend/pyproject.toml 均声明 Python >=3.11，FastAPI >=0.110、SQLAlchemy >=2.0.29、Alembic >=1.13、Pydantic >=2.6 等范围，PostgreSQL 驱动为可选 `psycopg2-binary>=2.9,<3`；它们不是完整锁定版本。数据库来源为 `app/core/config.py` 的 Settings（env_file=.env、默认SQLite）和 `app/core/database.py` 的连接构造；Alembic env 从 Settings 取得 sync_database_url。未读取真实 .env 内容或连接配置中的数据库。环境默认值不证明当前在线数据库类型。

## 3. 历史发布基线对照

| 字段 | 本地历史证据 | 状态 |
|---|---|---|
| 最近已记录成功API发布 | 2026-11-13，CONTINUOUS_AUTH_API_DEPLOYED | VERIFIED_HISTORY |
| source | `5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673` | VERIFIED_HISTORY |
| Image ID | `sha256:bec45d3a4bdfa770cc55be324b41d8e87d27143d894f318d178731a39c60e4c8` | VERIFIED_HISTORY |
| schema | f3c4a7b9d10e | VERIFIED_HISTORY |
| Compose Project / PG | lensflow_s1_de6826c95049bd23 / 16.15，见媒体发布准备与旧回执 | VERIFIED_HISTORY |
| 今日在线image/source/schema/健康 | 未SSH、未探测公网、未连库 | NOT_VERIFIED |

实际读取了主项目三个指定交接、微信四个指定交接及相关回执。哈希索引见 [historical-evidence-index.json](lf041-evidence/historical-evidence-index.json)。历史部署 context.tar 内文件逐项与 source-manifest SHA256 校验，并与当前同路径比较，见 [historical-deployment-comparison.json](lf041-evidence/historical-deployment-comparison.json)。这一步没有运行镜像或访问服务器，不能代替线上 source/runtime 校验。

微信冻结 Unified Login receipt 的 source 为 `4c2298512b1e2067ae48c600489f054011d2e89b7f9697affc516c90d92d1e7e`，其基础是历史 cloud source 加 Unified Order；不是微信原始 backend 的整体源码身份。候选构造器通过冻结包叠加必要文件，恰好说明“原始backend”和“可评审cloud候选”是不同对象。

## 4. 差异数量、口径与逐模块分析

后端应用口径：`backend/app/**`、`backend/alembic/versions/**`、pyproject.toml、alembic.ini、Dockerfile，共 **153 个路径**。

| 分类 | 数量 | 含义 |
|---|---:|---|
| 字节相同 IDENTICAL | 19 | 当前两端同路径SHA256相同 |
| Python AST相同、文本不同 TEXT_ONLY | 57 | 行尾/格式等文本变化；不表示运行时依赖相同 |
| 实质或非Python文本差异 DIFFERENT | 32 | 需按职责审查；包含alembic.ini及迁移parent |
| 仅主项目存在 CANONICAL_ONLY | 45 | 不能因微信缺少就删除主项目能力 |
| 仅微信存在 CANDIDATE_ONLY | 0 | 新模块已被前置整合，不能据此声称历史生产已有 |

因此 **134 个路径字节不一致/缺少，其中77个为实质差异或主项目独有，57个仅AST等价文本差异**。含测试/脚本的完整backend比较另为252个路径：32相同、91文本差异、48实质差异、77主项目独有、4微信独有。两种口径不能混算。完整逐文件 SHA256 与定义级变化见 [source-diff-manifest.json](lf041-evidence/source-diff-manifest.json)、[semantic-module-deltas.json](lf041-evidence/semantic-module-deltas.json)。

### 4.1 认证与身份

主项目 `deps.py:22` 通过 not_revoked_predicate、当前可信手机号来源、is_active、customer scope精确路由、管理员role claim和synthetic策略解析身份。微信 `deps.py:17` 主要读取User/is_active，没有同等的撤销/租户/客户scope保护。security.py、auth.py、Settings及User模型也不是同一代实现，必须KEEP_CANONICAL。

新增客户短信文件在两边都存在，但微信 main 没有挂载该router，且其原始后端缺少 PrivateAuthRoute、sms_auth相关模型等依赖。静态内部模块检查记录 **11个缺失导入位置**，不代表11种唯一模块；见 [missing-internal-imports.json](lf041-evidence/missing-internal-imports.json)。不能在原始微信后端直接声明“短信已集成可用”。

客户短信的意图是复用原 login OTP用途、同一验证器、手机号锁和配额，验证真实sms来源后决定创建client或登录既有身份；不新增B端注册入口。新客户principal需要可信手机号。已有admin客户投影仍需单一显式User ID、source绑定、真实手机号及微信绑定；禁止把普通B端角色统一投影成客户。

新代码source变化涉及持续认证、staging auth及admin客户投影的多处source绑定，必须在后续精确发布计划中保持一致；不能删除绑定、重置Pepper、退款计数或恢复旧试点作为合流捷径。SMS_ENABLED等真实值未读取，真实发信和新微信授权未执行。

### 4.2 统一预约与订单

当前主项目 `customer_workflow.create_booking` 将创建Booking、ensure_booking_service、幂等键持久化放入同一事务；重放返回同一预约并核对登记。Company审核与bookable摄影师校验仍在原事务内。服务UUID是伴随登记，**不在预约时额外创建生产Order**。

Service恰有Booking或legacy Order一种锚点，分别unique；归属快照在查询时重新与真实客户、公司核对。查询按客户限制生产关联，可信Booking/Order匹配才挂接；多生产关联返回LINK_REVIEW_REQUIRED并关闭动作。无可信Booking关联的旧Order单独历史锚点，不迁移/重写客户身份。

统一列表的状态、selection/retouch/delivery动作由真实业务资源和阶段派生；游标HMAC绑定用户，服务端优先级＋最近活动＋数字锚点＋UUID排序，不能以客户端数组模拟持久稳定标识。列表更新过程中不是全量历史快照，跨页高并发更新下仍需实际PG验证。

取消/改期只针对本人pending且无生产订单；公司拒绝需要canonical company_admin及同租户，并保留真实原因。`serviceId`是32位小写hex，生产Order/Booking仍使用数字ID；不得互相强制转换或用同一个query参数混用。

### 4.3 选片与修图

选片通过既有 `change_selection`、expected_revision、quota与合法成员集合检查，提交创建RetouchTask。保留原域模型和状态机，不用新Service表替代SelectionSubmission。

新review请求要求完整expected_versions，每项task_id/version_id严格整数、去重，确认和反馈互斥；写入按客户行锁、订单行锁读取最新状态与版本集合，不一致409；反馈绑定所审版本，最终确认仅WAITING_CLIENT_CONFIRM→WAITING_DELIVERY。上传新版本持有相同订单锁并检查阶段，供后续PG并发验证复用。

**旧确认缺口的当前结论必须分层**：

- 当前canonical `retouch.py:307` 已接受RetouchConfirmationRequest，并在无body时409；该修改发生于正式LF-041之前。
- 当前微信原始 `retouch.py:303` 仍是无版本确认：可代摄影师从RETOUCHING推进，再把全部task设confirmed。
- 当前canonical的 `orders.py:54` 通用status仍允许普通client JWT绕过版本检查；`retouch.py:169/226` 反馈与单任务status也未版本化，均应列入LF-042入口审查。
- customer-scoped token的白名单单独挡住通用status；**不能据此认定普通历史client token也被挡住**。

历史strict XFAIL仍存在微信 `backend/tests/postgres/test_retouch_cloud_scope.py`，完整名称 `test_retouch_cloud_scope_legacy_unversioned_confirmation_is_denied`，断言旧接口409，strict=True。微信原始实现仍与该断言冲突；canonical已经有前置补丁，若在canonical套用同strict XFAIL，可能XPASS(strict)失败，需LF-042正式处理。本轮未执行它。

### 4.4 媒体、成品与交付

主项目MediaGrant为有限TTL、header-only、独立audience；兑换时重查当前用户、scope、订单归属、媒体storage_key摘要与当前发布状态。retouch新增只允许当前已发布版本的preview；下载原图路径不开放。delivery须真实DELIVERED/ARCHIVED记录，按文件magic识别支持格式并受限流/大小/并发预算约束。private/no-store和匿名拒绝必须保留。

正式交付继续复用Delivery与既有成品/rendition路径，不能用临时预览、原片或测试素材冒充最终成品。主项目的rendition能力、能力校验和storage读取不能被微信旧实现替换。

小程序 `private-media-acceptance.ts:6` 的approvedProfiles仍为空。当前生产源码没有在失败时自动用Mock填满图库；缺少已批准传输会安全失败。Node桥接API通过不证明wx.request/wx.downloadFile对重定向和授权头的行为，公开工作室目录可见也不证明私有照片/相册可用。

### 4.5 其余32类差异的处理

bookings/orders/todos的scope、photos/selections/retouch/deliveries的摄影能力和对象权限，保留canonical；models User/Booking/Order及对应Schema保留身份/公司字段；image_editor、photo_access、photo_annotation、notification、storage保留主项目的资源和权限实现。main.py保留其middleware、路由和readiness逻辑，再审查新增挂载。alembic.ini/database/logging的配置差异不作为客户功能移植。57个AST等价文件没有重新拷贝价值。

完整 **153行逐文件决策表**在 [merge-decision-matrix.json](lf041-evidence/merge-decision-matrix.json) 及API矩阵报告附录；每行含双方状态、哈希、决策、原因、风险、归属任务及是否已提前移植。PORT_ADDITIVE表示增量来源策略，不是再次复制指令。

## 5. API契约与三类客户端

实际解析主项目127条、微信88条挂载路由，联合127条，无当前重复方法/路径。没有只依赖旧OpenAPI。每条的完整签名、声明响应、认证、权限口径、调用位置、三类客户端、冲突和策略见 [API兼容矩阵](LF041_API_COMPATIBILITY_MATRIX.md) 及 [机器可读矩阵](lf041-evidence/api-compatibility-matrix.json)。Pydantic字段补充见 [schema清单](lf041-evidence/request-response-schema-inventory.json)。未注解返回按源码字典/服务函数说明，未冒称网络响应。

矩阵标签为多标签：NEW_ENDPOINT 39、BEHAVIOR_CHANGE 14、UNCHANGED 54、SECURITY_CONFLICT 8、ADDITIVE_CHANGE 12、NEEDS_VERIFICATION 2、BREAKING_CHANGE 1；DUPLICATE_IMPLEMENTATION为0个路由注册。**NEW_ENDPOINT是两棵当前源码的比较方向，不是39个待上线微信新接口**；其中大量为主项目独有的既有能力。前置导入使service/review模块两边已同路径存在，但相对历史cloud仍是新增。

| 客户端 | 兼容结论 |
|---|---|
| 已发布旧微信 | NOT_VERIFIED：未找到可绑定“当前已发布”的包/版本。历史M2-R2明确开发预览。保留旧预约/订单/选片/交付适配器，CAS旧确认必须安全拒绝或升级；不能无版本放行。 |
| 最新本地微信 | 依赖service-orders、retouch-review、客户sms新契约。源码production/live不等于这些API已线上可用。媒体profile、PG16.15、真实登录/业务/相册仍待验收。 |
| 当前Web | 保留B端全部路由和权限；retouch API helper已被前置修改为要求版本参数，但本次搜索未发现产品页面直接调用confirmAllRetouch。未找到调用不等于外部旧调用不存在。构建记录不能替代完整业务验收。 |

## 6. 迁移与发布依赖

详见 [迁移审查](LF041_MIGRATION_REVIEW.md)。主项目14定义、微信8定义，各自单head、无缺失parent、无仓内重复revision；跨仓同名g1父链不同。主项目f3→g1静态适用，数据库实际revision、行数、约束和锁影响NOT_VERIFIED。

建议路径：**LF-042安全收口 → LF-043订单合流复核 → LF-044短信合流复核 → LF-045 PG16.15恢复副本预演 → 精确预发布与真机端到端 → 另行正式发布**。前置源码已经存在，所以LF-043/044需要先核对来源与差异，不重复整树移植。LF-042可使用最小review/grant依赖，不把统一订单表或客户短信合流捆进CAS修复提交。

API先发布期间：继续旧稳定路径与响应形态、历史数字ID、原认证和租户边界；新UUID路径并存。旧确认的安全性优先于盲兼容，不为旧空请求补最新版本。先保证canonical新schema及旧客户端兼容测试，再让新小程序依赖新API。失败时使用**明确接受g1且保留安全修复的兼容回退镜像**；保留Service UUID及新表，不默认downgrade、旧镜像直退或覆盖活库。

## 7. 风险与发布阻断

共12项：P0 4项、P1 6项、P2 2项。逐项来源、触发、影响、已有测试、建议与任务见 [risk-register.json](lf041-evidence/risk-register.json)；带行号摘录见 [source-excerpts.json](lf041-evidence/source-excerpts.json)。

| ID | 等级 | 关键问题 | 归属 |
|---|---|---|---|
| R01 | P0 | 通用status绕过版本确认 | LF-042 |
| R02 | P0 | 原始微信backend认证/权限回退及依赖缺项，禁止整树发布 | LF-043/044 |
| R03 | P0 | g1迁移父链与回退readiness不兼容 | LF-045 |
| R04 | P0 | 微信私有媒体平台准入为空，发布闭环未完成 | 后续真机/预发布 |
| R05 | P1 | 旧无body确认契约破坏，strict XFAIL与当前canonical不同 | LF-042 |
| R06 | P1 | 旧反馈/单task status绕过版本语义 | LF-042 |
| R07 | P1 | 迁移后旧API窗口缺登记、多重生产关联 | LF-043/045 |
| R08 | P1 | 新source与持续认证/客户投影绑定不一致 | LF-044/发布 |
| R09 | P1 | 提前开发与真正审计基线混淆、重复移植 | LF-041/042 |
| R10 | P1 | 未绑定旧正式小程序包与当前在线基线 | 后续发布 |
| R11 | P2 | 27项历史Jest失败与Live/Mock夹具治理 | 后续测试治理 |
| R12 | P2 | ORM整数引用/快照缺FK及版本序号唯一约束 | LF-045评估 |

风险记录的releaseBlocker表示本次可发布候选的门禁，不表示每一项都必须塞进LF-042。R04/R10不能靠更多单元测试消除。

## 8. 已有测试与证据等级

- VERIFIED_SOURCE：当前路径/函数、哈希、AST路由、migration图、静态权限边界。
- VERIFIED_HISTORY：11/13部署回执、11/15候选PG14.24及Jest报告、正式LF-041前11/19本机测试产物。
- INFERRED：指定普通client状态请求满足当前路由和状态机的旁路链；尚未在LF-041执行请求复现，也不声称线上已被利用。
- NOT_VERIFIED：当前线上版本/数据、已发布微信包、实际PG16.15迁移/并发、真机私有媒体与相册、新包真实登录。
- BLOCKED：发布准入，原因是上表P0/P1证据与兼容门禁未满足。

历史微信Unified Login全量报告为 **933 passed / 27 failed / 960 total**，与前一阶段903/27/930相比新增失败0、原27名称相同。失败归因以实际JSON对照与报告为准，集中旧Mock/认证默认假设和Live空夹具；没有把它们改成通过。正式LF-041前已有183项SQLite回归、67项客户端定向、1项Node→Uvicorn回环测试通过的文件；这些不验证PG并发、微信设备、全量Jest或发布。前置测试时间、作用域及哈希独立保留，未在LF-041重跑。

## 9. LF-042入口与范围

见 [LF-042交接](LF041_TO_LF042_HANDOFF.md)。开始条件为：先认可当前工作树含前置补丁的事实，再审查普通client JWT的全入口保护和旧协议升级策略；随后按LF-042授权范围设计/实现。**LF-041完成不构成LF-042至LF-045实施、远端访问或发布授权。**

## 10. 工作区变更范围核对

正式LF-041原文到达后允许的新增文件仅位于：本报告、API矩阵、迁移审查、LF-042交接及 `docs/handoff/lf041-evidence/`。采集/派生脚本也只在该证据目录，仅读源、Git和已有产物。未覆盖旧交接。

实际执行：Git分支/HEAD/log/status/diff查询；源码/模板/测试与历史回执阅读；Python AST静态解析；SHA256；归档成员读取核验；JSON/XML既有结果解析；报告内部一致性和冻结源码复核。

未执行：新业务代码修复、git reset/clean/stash/checkout/commit/push/merge/rebase、应用测试、Alembic命令、数据库连接、Docker操作、SSH、公网探测、供应商调用、凭据读取、认证开关修改、真机或UI操作。读到正式说明时没有在跑的Python测试进程；保留的Node进程未操作。先前进程的输出文件只作为前置历史证据，不续跑。

产品源码冻结前后哈希/新增遗漏检查见 `lf041-evidence/audit-integrity.json`。该核对不包括本次新增审计文档本身引起的Git条目增长，也不将前置产品改动抹去。若其他工作同时变动被冻结文件，应报告漂移而非重写原基线。
