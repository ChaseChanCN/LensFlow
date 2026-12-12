# LF-043 客户统一订单合流报告

验收日期 2026-11-20（Asia/Shanghai）。本地合流与回归通过，公网发布准入保持 NO_GO。

本阶段以 LF-042 收口后的主仓工作树为基线。统一服务登记、路由、状态映射和预约幂等事务来自正式 LF-041 之前保留的增量。本轮复核这些能力并补齐历史关联、并发和分页边界。阶段依据见 [LF-041 接口兼容矩阵](LF041_API_COMPATIBILITY_MATRIX.md)。

## 本轮安全与正确性修补

| 场景 | 合流结果 |
| --- | --- |
| 旧数字订单关联预约 | 客户订单列表和详情只关联同客户、同公司且预约 ID 一致的预约。历史错链仍可读取本人订单，响应中的 `booking` 为 `null`。双方公司为空的合法历史关联继续返回预约摘要。 |
| 历史待确认预约已经挂接生产单 | 摄影师确认预约时，在已有预约行锁内检查可信生产关联，拒绝创建第二张生产单。客户或公司不匹配的历史孤立生产单仍按其独立身份保留。 |
| 并发工作室拒绝 | 预约行锁取得后重新读取服务拒绝结果。首先提交的结果和原因保持稳定，重复拒绝返回同一服务 ID 和已拒绝状态。 |
| 审阅动作 | 统一订单的修图入口与 LF-042 共用任务状态和批大小限制。订单满足阶段及当前版本条件，且任务数不超过 100 时才标记可审阅。 |
| 服务列表续页 | SQLite 使用同一个精确到微秒的顺序计算排序和游标继续位置。PostgreSQL 使用原生时间排序。相同时间仍按数字锚点和 UUID 稳定排序，游标格式及客户绑定保留。 |

## 兼容约定

预约创建、服务 UUID 登记和幂等键同事务提交，成功重试返回同一预约和服务。生产单在合规工作室确认时创建。服务 UUID 贯穿预约、排期、选片、修图和交付。多个可信历史生产关联进入 `LINK_REVIEW_REQUIRED`，生产操作关闭。

最新微信客户端用 32 位十六进制 `serviceId` 导航统一服务，用单独的数字 `production_order_id` 访问选片、修图和交付。旧预约链接通过按预约查询的接口定向解析同一服务，避免全量查找。客户端统一订单 Jest 22 项通过，TypeScript 检查通过。 [微信证据](lf043-evidence/wechat-client.txt)

## 文件与证据

| 文件 | 用途 |
| --- | --- |
| `backend/app/services/customer_workflow.py` | 提供预约与生产订单的共有匹配谓词。 |
| `backend/app/api/v1/bookings.py`、`customer.py` | 在生产成单和旧订单读取路径执行同一匹配条件。 |
| `backend/app/api/v1/customer_services.py` | 在预约锁下读取当前拒绝结果。 |
| `backend/app/services/customer_service_orders.py` | 对齐修图动作资格，修正 SQLite 续页排序。 |
| `backend/app/schemas/retouch.py`、`backend/app/services/retouch_review.py` | 共享修图审阅数量上限。 |
| `backend/tests/test_unified_orders.py`、`backend/tests/postgres/test_unified_orders.py` | 覆盖历史归属、稳定服务身份、分页、合法操作和数据库竞争。 |

修改前后 SHA256 见 [代码与测试差异](lf043-evidence/source-changes.json)。SQLite 67 项通过，退出码 0。覆盖统一订单、全链路、旧预约和订单端点及客户桥接。 [SQLite 证据](lf043-evidence/sqlite-final.txt)

隔离 PostgreSQL 18.6 通过 20 项，退出码 0。两个实际数据库会话由 `pg_blocking_pids` 确认等待关系。相同幂等键只创建一条预约和一个稳定 UUID，并发拒绝保留首个原因。测试还覆盖真实 API 从预约到交付、跨租户和多关联历史、24 条跨页数据及精确时间排序。数据库清理计数为 0，专用实例已停止并移除。 [PostgreSQL 证据](lf043-evidence/postgres-final.txt)

首轮 PostgreSQL 套件在切换用例时触发了已有的公司数据降级保护。验收夹具改为在经所有权验证的临时库上只迁移一次，并在用例之间清理合成数据。生产迁移的降级保护继续生效。 [首次夹具诊断](lf043-evidence/postgres-initial-fixture.txt)

本阶段在本地隔离数据上复核 canonical 后端。生产数据登记、迁移切换对账及回退镜像验收属于 LF-045，微信真机发布包另行验收。
