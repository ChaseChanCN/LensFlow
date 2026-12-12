# 真实 PostgreSQL 迁移

本机新建回环 PostgreSQL18.6 独占 cluster，未重启原 PostgreSQL14 服务。原 PG 专用套件 173 项通过。新 S1 PG18 套件 28 项通过，包含旧 a8c0e2f4b656 Schema + 合成 PhoneIdentity 升级保留、c9d1e3f5a767 约束及已有 WechatIdentity 时拒绝有损降级。

授权服务器独占 Docker PG16 已从空库真实升到 head，32张表、OID16385；后续更新重复检查仍是相同 OID/head。应用角色非 superuser。迁移前检查 APP_ENV、目标 role/database/marker、未知非空库及 revision。

PG16 多进程审计结果暂 NOT_VERIFIED；不能用 PG18 结果替代此批次。原始迁移输出见 server-migration-retest.json 等。绝不对未知库执行 Alembic 或全局 drop。
