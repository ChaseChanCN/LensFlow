# LF-041 数据模型、迁移图与 PostgreSQL 16.15 预演审查

状态：静态审计完成；**未运行Alembic，未连接数据库**。完整文件与revision哈希见 [migration-graph.json](lf041-evidence/migration-graph.json)。当前线上schema仅有历史f3记录，不能从本地head推断。

## 1. 两条真实迁移链

主项目：

```text
5e0b2fd720d3 → f3a1c2d4e5b6 → b2d4a6c8e010 → c4e6a8b0d212
→ d5f7a9c1e323 → e6a8c0d2f434 → f7b9d1e3a545 → a8c0e2f4b656
→ c9d1e3f5a767 → d0f2a4b6c878 → e1a3b5c7d989 → f2b4c6d8e090
→ f3c4a7b9d10e → g1d5e8b2c901
```

微信原始backend：

```text
5e0b2fd720d3 → f3a1c2d4e5b6 → b2d4a6c8e010 → c4e6a8b0d212
→ d5f7a9c1e323 → e6a8c0d2f434 → f7b9d1e3a545 → g1d5e8b2c901
```

主项目14定义、微信8定义；各自单head、无缺失parent、无仓内重复revision。采集使用Assign和AnnAssign，避免遗漏初始两个带类型注解revision。g1是**跨仓同名不同父链**，不是主仓本身存在两个head。

| 项目 | canonical g1 | raw candidate g1 |
|---|---|---|
| down_revision | f3c4a7b9d10e | f7b9d1e3a545 |
| SHA256 | 9c95323816914bb41425c7faf52826641fb724cc31920b1c7f5507bd02ec32e9 | 95c67e671aa69fd722878076349fb0981643afdfb9476bf6e612e8c55e3b9081 |
| 含义 | 适配完整f3租户/身份链 | 旧微信backend的短链 |

封存cloud候选已经把g1 parent绑定为f3；不能再把raw文件复制回主仓。后续冻结source manifest必须包含迁移字节、父链、head与依赖模块，不能只核对revision字符串。

## 2. 模型、外键和约束

`CustomerServiceOrder`：32位字符串主键，默认UUID hex；booking_id与legacy_order_id各unique、各有CASCADE外键；CHECK保证恰有一种锚点。client_id非空且索引，company_id可空且索引；二者是快照，当前没有FK。resolution仅NULL/rejected，reason文本，preferred_time为5字符；模型/迁移没有数据库级HH:mm CHECK，API验证是当前边界。

`StudioPublicLogo`：company_id主键、storage_key、digest、mime、size_bytes、updated_at；当前company_id无FK，digest/size未追加数据库CHECK。只有经公司管理员显式上传、经审核公司公开接口才读，不能借用客户私图。删除公司/锚点时的存储生命周期需后续核对，不在LF-041自动清理。

`RetouchTask`、`RetouchVersion`、`RetouchFeedback`以整数关联，但当前ORM未定义task→order/photo、version→task等FK，也未定义(task_id,version_no) unique；version_no来自count+1。应用通过订单锁串行上传/确认是现有主要保障。LF-045要比对**实际PG约束**，不能把ORM声明不足等同于已经读到生产孤儿。加强约束会成为独立迁移，不能混入无schema变更的LF-042安全修复。

状态仍由Booking.status、Order.status、SelectionSubmission和RetouchTask等业务记录权威维护。Service不是另一套生产状态机；rejected是客户展示及登记resolution，底层兼容Booking cancelled。

## 3. 回填、歧义和可重复性

g1升级创建两张伴随表/索引，不修改既有Booking、Order、身份或媒体。backfill按主键分500批：每个Booking补一个服务；没有匹配可信Booking（ID＋client＋NULL安全company相等）的生产Order补一个legacy服务。已登记锚点跳过，不重发UUID。

PostgreSQL回填持有 `LOCK TABLE customer_service_orders IN SHARE ROW EXCLUSIVE MODE`，以序列化补录与在线创建。该锁不自动冻结所有旧Booking/Order写入，也不保证整个切换时窗没有新缺项。迁移完成后旧API仍可能新增Booking而没有服务登记；应在审查的切换/停写边界对账并insert-missing，不能靠循环一次就声称生产完全同步。

区分三类幂等性：

1. **整个upgrade不可任意重复执行**：建表/建索引依赖Alembic版本控制，不是IF NOT EXISTS脚本。
2. **backfill对既有锚点为insert-missing**：重复补录保留UUID；仍要在同一准确schema和锁策略下执行。
3. **API创建幂等**：客户行锁、幂等键/指纹和唯一锚点同事务；需要实际PG双会话竞争验证。

一预约有多个同客户同公司生产订单时，查询返回LINK_REVIEW_REQUIRED，不猜一个production_order_id。跨公司/跨客户错误Booking链接作为独立legacy登记，查询重新校验归属；不得为“统一列表好看”自动重写历史client/company。

## 4. 新旧schema与镜像兼容

旧API路径可以继续存在，但旧镜像不因此自动兼容g1。历史f3的schema_readiness精确要求f3；当前forward要求g1。g1后直接回滚历史镜像会让ready失败，即使多数旧SQL可读取旧表。

新API `create_booking`无条件写Service登记，不能在尚未迁移g1的库上先上线。生产顺序必须协调加法schema、旧API窗口、数据补录和新API替换；不是“先随意发布API，报缺表再迁移”。

g1 downgrade在Service有记录或Logo有记录时主动拒绝。f3 downgrade也对绑定邮箱/controlled_fixture来源有保护。因此不应提供通用的 `downgrade f3` 自动回退；禁止删新表、丢UUID、覆盖活库或删卷。

建议兼容回退镜像：以准确已部署基础应用为起点，保持原API和身份/租户安全，显式允许经过验证的g1伴随表/版本并检查必要结构；保留CAS安全修复。回退旧客户端时保留UUID登记及数据库schema。任何恢复数据库的方案都要另审停写、备份当前状态、一致性及恢复授权，不复用镜像回退授权。

## 5. LF-045 PostgreSQL 16.15恢复副本预演方案

以下是后续执行方案，**本次未实施**。历史已有PG14.24临时合成库测试；不能替代16.15同版本和生产备份副本。

### A. 来源与隔离门禁

- 在新、明确范围授权下核对真实source/image/schema、PG16.15、项目/库/角色/卷及静态包；不使用旧SSH次数。
- 获取私密一致性custom dump和必要媒体清单，记录字节数、SHA、时间、原revision和表数，不把客户数据放进公开报告。
- 新建仅本任务拥有的隔离PG16.15副本，校验准确database OID/owner/nonce/host/port；网络和provider关闭，禁止连接production DSN；所有破坏性预演只发生于该副本。
- pg_restore后检查restore错误、schema、约束、序列、扩展、时区及行数；先证明备份可恢复，再升级。

### B. 升级前数据基准

- users/PhoneIdentity/WechatIdentity/EmailIdentity/JWT撤销/公司/成员/Booking/Order/Photo/Selection/Retouch/Delivery表数及关键非敏感摘要。
- 抽查NULL-company历史；Booking与Order的client/company不符；同Booking多个Order；无可信Booking的Order；孤儿引用；现存inactive/suspended记录。
- 记录已验证身份来源、角色、is_photographer、is_bookable，不修补verified、不创建运营账号。
- 验证source-bound持续认证和明确管理员投影需要的配置关系，但禁用外部真实发送。

### C. f3→g1验收断言

- 唯一head、父链与canonical字节一致；升级只新建伴随结构，原业务表/身份主键、状态、媒体storage_key摘要不变。
- 每个Booking恰有一个登记；每个无可信Booking的旧Order恰有一个legacy登记；两锚点互斥、unique、外键/CHECK/索引真实存在。
- 重复backfill不改变已颁发UUID；异常多重关联返回LINK_REVIEW_REQUIRED；跨客户和跨公司信息不泄露；非本人服务404。
- 相同幂等键双会话→一Booking＋一Service；不同载荷同键409；同一UUID贯穿确认与生产Order建立。
- pending取消/改期/拒绝在合法事务中保存，已确认后409；并发确认与取消结果不能同时成功。
- PG原生时间戳/NULL安全比较/排序/跨页游标验证；24条以上跨页无重复漏页；不以SQLite文本时间排序代替。
- 获取锁等待、statement_timeout、lock_timeout、事务时长和批量回填耗时；验证死锁/超时失败不会半写或重发UUID。

### D. 安全和兼容验收

- LF-042所有修图写入口：普通client＋customer scope两类令牌；旧无版本拒绝；stale/incomplete/foreign版本409/403或明确拒绝；并发确认/反馈只提交一次；发布赢则旧版不确认，确认赢则晚上传拒绝。
- 修图preview授权在新版本/确认后失效，过期/匿名/跨租户拒绝，不能下载修图原图。
- 旧预约、数字订单、选片、交付接口继续运行；新UUID列表与旧资源一致，Web B端公司/摄影师/平台隔离不变。
- customer SMS新建仅client，既有用户ID稳定，冲突不静默合并、OTP来源/消费/重放/限流保持；无需真实供应商即可验内部边界，真实送达单列后续验收。
- 在g1运行兼容回退镜像，通过readiness及旧接口；有Service/Logo时downgrade明确拒绝，既有UUID保留。

### E. 切换模拟与恢复

- 模拟旧API继续创建Booking→升级backfill→切换期间再写→补录对账→新API服务；确认缺失锚点为0再开放新客户端。
- 模拟构建失败、迁移锁超时、API无法ready、业务接口不兼容；每个分支明确是否停在旧API＋g1兼容镜像，保存失败证据。
- 不把删除新表或回滚客户身份作为自动恢复。不复用旧管理员密码例外，不自动开启成员摄影/预约能力。

## 6. 当前结论

**VERIFIED_SOURCE：主仓f3→g1在其静态图上适用。NOT_VERIFIED：线上实际revision、生产备份恢复、PG16.15迁移/锁/并发及回退镜像运行。**LF-045可按本方案准备后续评审，LF-041没有授权执行其中任何数据库或服务器步骤。
