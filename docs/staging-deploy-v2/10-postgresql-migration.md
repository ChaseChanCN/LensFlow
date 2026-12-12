# S1-Deploy-V2 — PostgreSQL迁移

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

本轮远端PG启动和迁移均NOT_EXECUTED；空白本地Engine仅Compose create，PG进程也未启动，没有新数据库OID或迁移证明。c9d1e3f5a767是批准目标，不是本轮服务器结果。

上一轮S1-Build run-03在相同Source的本地PG16.15完成c9d1e3f5a767/32表，只作为保全历史。未来仍需真实新库名称/owner/marker/OID、空库与角色校验，不能继承旧OID16385或使用旧卷。
