# 当前架构审计

实际入口 `backend/app/main.py:app`；配置来自 pydantic-settings，连接使用 DB_PG_*，不能把示例 DATABASE_URL 当作有效配置。API 与 Alembic 均用同步 SQLAlchemy/psycopg2；原配置保留 asyncpg 名称但不替代同步驱动。

当前迁移 head=c9d1e3f5a767，共9个 revision，容器实迁移得到32张表。启动只检查 Schema，不升级。User/PhoneIdentity/WechatIdentity、JWT 与客户业务路由复用现有实现。

原有根 Compose 是 production 配置，带数据库公开映射和示例 fallback；本轮保留原文件，新增独立 S1 入口。未读取实际 .env、生产密钥、开发/生产业务库。基线已有微信桥接脏改动完整保留。Git与源码指纹见 evidence/workspace-before.json。

认证配额由数据库维护；媒体 admission 是有界的每 worker 配额，不能描述为全局分布式限流。详细来源见 evidence/architecture-audit.json。
