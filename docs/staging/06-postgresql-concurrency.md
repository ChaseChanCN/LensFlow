# PostgreSQL 并发验证

本机 PG18 新增套件 28 项通过：跨进程 code 预留、proof重复、手机号/OpenID竞争、预约幂等/确认、选片CAS/提交和正式交付发布。通过真实独立进程和数据库约束，无全局单 worker 兜底。

两个独立 TCP FastAPI 服务共享一个非 superuser owned DB 完整闭环通过，实际请求进程ID [1988, 5716]。每个竞争组两进程；19项既有微信受控HTTP契约同时在真实 PG 上复用。

服务器另起受限 PG16 测试容器，CPU0.5、memory256MiB、PIDs96、readonly/无外部端口。它仅创建新 lensflow_test_* 库，最后应核对 catalog 与初始相同。目前 SSH banner 超时，结果/残留状态未知，保留 NOT_VERIFIED，不描述为已通过或已清理。
