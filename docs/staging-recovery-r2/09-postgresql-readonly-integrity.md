# PostgreSQL有限只读完整性计划

本轮NOT_EXECUTED_REMOTE_FROZEN，连接/查询均0。实际database/OID/owner/comment、schema、WAL、合成数据与卷完整性没有新证据。postgres-readonly.json中expectedOnly不代表观测值。

预期应用库与owner为 `lensflow_s1_7559cb5ce249331c_app`，历史OID16385，comment为S1既有owner marker，revision为c9d1e3f5a767。获批后先确认PG容器、卷、daemon和只读访问条件，再建立一个受控会话：BEGIN READ ONLY，statement_timeout≤1000ms，lock_timeout≤200ms；最多五条已审查固定查询，随后ROLLBACK并关闭连接。

查询类别白名单为database_identity、alembic_revision、required_tables、synthetic_ids、synthetic_relations。前三项缺失不能标catalog匹配，合成存在性必须有对应查询。工具不接收SQL字符串或执行数据库操作。旧资源User10/11/12、Booking4、Order4、Photo10/11/12、Delivery2、selection revision3仅供已核实独占实例内的小范围关系确认，不读取真实客户内容。

OID/owner/marker/revision变化、WAL异常或卷来源不符立即暂停，不修复、不迁移、不dump/restore、不建删库、不VACUUM/REINDEX/amcheck/全表COUNT。PG进程、连接、schema、合成记录、窗口内无错误和全量完整性分别记录；连接成功永远不等于数据库无损。

R2本地校验还要求事务回滚及连接关闭的明确结果，缺失即拒绝。即使全部模拟catalog匹配也仍DATA_INTEGRITY_NOT_FULLY_VERIFIED，不产生真实数据库验收等级。
