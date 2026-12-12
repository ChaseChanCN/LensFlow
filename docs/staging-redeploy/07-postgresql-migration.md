# S1-RD — PG迁移

生成于 2026-10-24T10:00:32.204651+00:00。

新runtime入口只允许非超级用户、dbname/owner/current_user/marker全匹配且无用户关系对象的空库；记录当前OID，不使用历史16385。advisory lock防并发；非空库含已迁移库都拒绝自动重跑。没有连接远端PG、没有创建数据库或运行迁移。UID70非root+只读root初始化与卷权限仍需在独立构建/测试环境实测。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
