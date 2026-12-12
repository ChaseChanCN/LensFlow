# LF-042 修图确认安全交接

交接日期 2026-11-20（Asia/Shanghai）。状态 **`LF042_CODE_COMPLETE_TEST_PENDING`**。本地代码、回归与隔离 PostgreSQL 证据见[回归结果](LF042_REGRESSION_RESULTS.md)。公网发布准入为 **NO_GO**。

## 基线和决定路径

主仓 `design-system` 的工作树是本次后端基线。改动前按 LF-041 清单复核了主仓 569 个文件及微信仓 493 个文件，全部与冻结 SHA256 相符。保留了前置补丁的旧确认版本参数、新审阅接口、历史任务兼容、用户和订单锁、客户身份投影与路由白名单。主仓的 JWT 撤销、可信号码和租户检查继续由 canonical 依赖执行。微信原始后端只提供测试设计参考。证据见 [LF-041 交接](LF041_TO_LF042_HANDOFF.md)及[本轮哈希](lf042-evidence/source-changes.json)。

确认及反馈现在汇入 `app.services.retouch_review.decide_review`。服务先锁客户行，再锁并刷新订单行。按订单读取最多 100 个任务及每个任务的最新版本，校验订单处于客户审阅阶段、每项都具备可审阅版本，且请求映射与数据库的完整映射相同。历史 `confirmed` 任务仍参与这次完整比较。

确认把全部任务设为 `confirmed` 并推进至 `WAITING_DELIVERY`。反馈将选定任务标为 `rejected`，保存客户提交的版本与意见，并退回 `RETOUCHING`。订单、任务、反馈和时间线同事务写入，响应在事务内构造，提交失败显式回滚。旧反馈的通知在成功提交后按原规则触发。

## 全部相关写入入口

| 入口或调用链 | 审查结论 |
| --- | --- |
| 新客户审阅 GET/POST | GET 核验客户归属并返回当前快照。POST 使用 canonical 客户权限和共享决策；普通与 customer-scoped 客户 JWT 均可走正式审阅。 |
| 旧 `confirm-retouch` | 前置实现已拒绝无请求体。本轮让旧接口直接调用共享服务并保留首个任务的成功响应。 |
| 通用订单 `PATCH .../status` | 源码审查发现前置状态机的客户审阅转换曾被通用写路径暴露。现在先核验对象权限，再拒绝进入待交付、从审阅退回修图或写入保留的客户决定事件。摄影师继续使用合法阶段发布审阅。 |
| 旧单任务反馈 POST | 原独立写路径选择服务器当时的最新版本。本轮改为校验客户端明确提交的完整集合，成功时仍返回绑定版本的反馈记录。 |
| 旧单任务状态 PATCH | 客户决定统一走审阅入口。摄影师的工作状态写入受租户、独立摄影能力、订单阶段和任务状态约束，预览发布走版本上传。 |
| 修图版本上传 | 继续由摄影师能力保护，上传与审阅共享订单行锁。上传的同步数据库和文件操作在请求工作线程执行，避免锁等待阻塞 ASGI 事件循环。版本号按该任务现有最大版本号递增，兼容历史编号缺口。待交付与后续阶段拒绝晚到上传。 |
| 选片与任务创建 | `customer_workflow.change_selection` 在选片阶段校验归属、选择版本与配额，使用订单锁同事务创建修图任务和选片事件。 |
| 拍摄原图、人工初筛及选片发布 | `photos.py` 推进上传后的分析状态，`selections.py` 发布选片并写选片事件；这些操作的目标阶段在修图审阅之前。 |
| 交付、归档与订单创建 | `deliveries.py` 的成品上传要求订单已待交付，随后写成品和交付事件；归档要求已交付。预约成单在订单早期阶段初始化。 |
| 统一服务列表及事件展示 | 服务列表与详情读取订单和任务状态派生入口，时间线读取返回已保存事件。通用状态入口保护 `confirm_retouch`、`request_changes` 与历史 `all_confirmed` 事件名。 |

媒体兑换继续校验客户归属、订单阶段、任务状态、同任务最新版本和存储标识。签发时绑定最近一次进入客户审阅的时间线记录。反馈后即使订单重新开放审阅，上一轮签给同一未修改任务的预览凭证也会被拒绝。上线切换前签发的旧版修图预览凭证需要重新申领。

## 文件与用途

| 文件 | 本轮变更 |
| --- | --- |
| `backend/app/services/retouch_review.py` | 提取前置的快照和决定，集中处理锁、完整版本比较、状态变更、结果和回滚。 |
| `backend/app/schemas/retouch.py` | 共用严格版本集合约束，定义新审阅和带版本的旧反馈契约。 |
| `backend/app/api/v1/customer_retouch.py`、`retouch.py` | 路由调用共享服务，保留旧成功响应并约束非客户的任务操作。 |
| `backend/app/api/v1/orders.py` | 保护修图审阅阶段的通用转换和事件名。 |
| `backend/app/services/customer_media.py` | 两处复用同一最新版本查询，修图预览授权绑定审阅轮次。 |
| `frontend/src/api/retouch.ts` | 旧反馈 helper 显式接收和发送 `expected_versions`。 |
| `backend/tests/test_customer_retouch_review.py`、`backend/tests/postgres/test_retouch_review.py` | 补充 HTTP 防回归、权限、媒体、实际 PostgreSQL 锁等待与事务回滚。 |
| `backend/tests/test_selections.py`、`backend/tests/test_photo_capability.py` | 让既有端到端反馈测试先完整上传、读取并提交版本；用带合法角色 claim 的管理员测试 JWT 实测权限拒绝。 |

交付范围为本地源码和测试。后续 PostgreSQL 16.15 Windows 合成验收已通过。正式发布的小程序包、微信私有媒体设备行为及历史待交付订单的状态来源均未核验。生产访问和部署次数为 0。 [同版复验证据](LENSFLOW_RELEASE_CONTINUATION_REPORT.md)

## 交接索引

- [API 契约](LF042_API_CONTRACT.md)
- [测试与回归](LF042_REGRESSION_RESULTS.md)
- [证据目录](lf042-evidence/README.md)
