# PostgreSQL与持久数据完整性计划

当前数据库、媒体卷及WAL恢复状态全部 `NOT_VERIFIED`。PG能连接、Schema正确、业务数据完整、备份可恢复是四种不同证明。

未来LEVEL 1按序：确认PG容器与卷归属、进程/启动恢复摘要 → 在准确应用库建立一个只读会话 → BEGIN READ ONLY并设置statement_timeout=1000ms、lock_timeout=200ms → 最多五条固定catalog/小结果查询 → ROLLBACK并关闭。不使用管理员连接业务库执行扫描，不启动另一个PG实例，不运行VACUUM/REINDEX/amcheck/全表校验或迁移。

预期应用库名和owner均 `lensflow_s1_7559cb5ce249331c_app`，历史OID为16385；comment须为既有owner marker，Alembic revision为c9d1e3f5a767。任何一项变化都记录并阻断，不能因看似新建成功而自动接受新OID或修改marker。OID与marker有一致性作用，不单独构成防篡改证明。

固定查询内容为当前database/OID/owner/comment、alembic_version、必需表to_regclass结果；合成订单4/照片10–12/交付2等仅在确认属于既有合成批次后做有界存在性/关系核对，不读取客户私有内容。不用全表COUNT制造恢复初期负载。媒体先核对卷/mountpoint和既有合成文件清单，不批量遍历或生成图片。

核对有限PG日志中crash recovery、WAL、checkpoint、corruption或I/O错误，分开保存“有告警”“未看到告警”“日志缺失”。启动完成不代表所有页无损；缺少完整性证据时继续 `NOT_VERIFIED`。

历史备份128568字节，SHA256 `4cde7b90634770bce465b108e0a66fdb251d0e237df6d67c9662b7f7e26b92c1`；新scratch恢复曾通过，OID17406，原库未覆盖且scratch清理有证据。这不证明重启后卷仍在或备份仍可读取。本轮不读dump、不恢复、不覆盖。

发现异常时保全当前状态，暂停后续负载。恢复必须单独批准：先验证当前备份/快照完整与归属，再在新空白独占scratch或独立卷恢复并验收；不得覆盖原应用库，不自动drop/downgrade/删除失败库或清空合成数据。恢复、清理和切换各自列明授权及回滚。
