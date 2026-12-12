# V3 PostgreSQL迁移

**本地：VERIFIED_LOCAL_POSTGRES_E2E。远端：NOT_VERIFIED — NOT_EXECUTED。**

当前真实Alembic head `d0f2a4b6c878`，10项迁移，无本轮新增迁移。独占本地PG16空库先验证身份、owner/comment和空结构，再运行upgrade；实际revision匹配。数据库 `lensflow_s1_0411592758e19434_app`，同名非superuser应用角色，UTF8、collation C、ctype C。其后单独重启PG、API及代理，订单、草稿、原图和成品SHA均保持。

本地证据：`artifacts/staging-deploy-v3/v3-20261031-pool-fix-local-01/result.json`、`artifacts/staging-deploy-v3/local-restart-01/result.json`。

远端尚未创建PG容器、角色、数据库或卷，未执行任何迁移；生产MySQL完全不属于迁移目标。远端遇未知非空库、owner不符或revision不符必须停止。
