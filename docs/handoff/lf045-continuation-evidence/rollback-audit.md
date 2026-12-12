# LF-045 兼容回退离线证据

历史 g1 兼容回退源码包已核验。它基于已归档的历史 f3 镜像，只增加一个 readiness 条件。归档中未取得对应的 OCI 或 Docker 镜像，本机 Docker 引擎管道不可用。历史源码缺少 LF-042 至 LF-044 阶段成果，当前合格回退候选仍需单独批准和验收。

## 可复查的证据

```json
{
  "historicalBase": {
    "context": "C:/Users/Chase/Desktop/LensFlow/artifacts/auth-continuous/api/20261113T081123815790Z-ab26c3ffa8f1/context.tar",
    "contextBytes": 1013760,
    "contextSHA256": "b970dea55e1494d40150fa7f0626da0655b9320543a42bec14e5a3e8882cf2fe",
    "manifestSHA256": "7796fa788b1ef6222e4ed887750a7bf0fb61b136babde5c3f8a02628257dc02b",
    "logicalSourceSHA256": "5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673",
    "historicalImageID": "sha256:bec45d3a4bdfa770cc55be324b41d8e87d27143d894f318d178731a39c60e4c8",
    "manifestEntries": 187,
    "memberSizeAndSHA256Verified": 186,
    "skippedMembers": ["deploy/staging-v2/.env.example"]
  },
  "historicalRollback": {
    "context": "C:/Users/Chase/Desktop/LensFlow-Wechat/docs/handoff/unified-order-evidence/release-candidate/rollback-context.tar",
    "contextBytes": 40960,
    "contextSHA256": "bc579db5191c8c9de70a9702164802a75b157852485b26f58d0694a7441db5d6",
    "manifestSHA256": "d29f83768fbb2281bd4a45a4b50cdcc07c1bddd5ed4df33317c926591aeec0fd",
    "logicalSourceSHA256": "eb6618c393d0f636c76185915a459657aa5689e80ff3f5d171e79512fdbecb49",
    "receiptStatus": "LOCAL_ONLY_NOT_DEPLOYED",
    "manifestEntries": 187,
    "changedRuntimePaths": ["backend/app/services/schema_readiness.py"],
    "baseReadinessSHA256": "a59f517fa1a12a3976178a2dad571bcffa9e698656ac8b503eb22343c40a2106",
    "rollbackReadinessSHA256": "9c406bcc7259bc245904359200da417b58261d4b63da226c53f31da29e88e2a6",
    "checkedRevisions": ["f3c4a7b9d10e", "g1d5e8b2c901"],
    "ociImageVerified": false
  },
  "historicalTest": {
    "report": "C:/Users/Chase/Desktop/LensFlow-Wechat/docs/handoff/unified-order-evidence/postgres-unified.xml",
    "reportSHA256": "660e792dfd0a3dbbe589ecc66b8e1060be013b92c7025f6a5d724a1f55f6c55c",
    "postgresVersion": "14.24",
    "case": "test_unified_rollback_bridge_accepts_additive_schema_without_losing_id",
    "passed": true,
    "rollbackContainerStarted": false
  }
}
```

两份逻辑源码 SHA256 经独立重算，两个外置清单均与各自 tar 内嵌清单逐字节一致。回退清单的源文件集合与基线一致。其唯一变更文件 SHA256 已核验，tar 的三个成员均为普通文件。对历史基线逐项校验时明确跳过环境类模板 `deploy/staging-v2/.env.example` 的内容。审查只读取已知本地文件和 tar 成员，没有把归档解包到工作区。

归档 Dockerfile 使用历史镜像 ID 作为 `FROM`，只覆盖 readiness 和清单。补丁继续检查旧必需表和列，并接受恰好一条 f3 或 g1 版本记录。g1 新增服务登记表与 Logo 表的结构不在历史补丁检查范围。历史 PG 14.24 用例把回退 readiness 模块载入**前向**测试进程，断言它接受添加式 schema，再由**前向**客户 API 读取同一 service ID。它提供了条件分支的实际数据库证据，回退容器及其 API 行为待验收。 [历史回退回执](../../../../LensFlow-Wechat/docs/handoff/unified-order-evidence/release-candidate/receipt.json) · [LF-045 合成库演练](../LF045_MIGRATION_REHEARSAL_REPORT.md)

## 新候选的验收条件

1. **镜像与来源可追溯。** 经独立批准冻结候选适用范围，记录基线、源码摘要、镜像 ID、OCI 或 Docker 镜像归档摘要及依赖来源。用归档启动实际目标镜像，并让运行时 source verifier 与预期摘要一致。
2. **g1 readiness 可实测。** 在经过所有权核验的隔离 PG 16.15 g1 库启动候选，断言 `/ready` 成功。检查候选依赖的表、列、约束及已注册 UUID。错误 revision、缺失结构及多 revision 记录应拒绝。以读写之后的校验证明服务登记、Logo 与已有订单归属继续完整。
3. **保留 LF-042 审阅决定。** 用普通客户和 customer-scoped 令牌执行完整版本集成功、过期或不完整版本集拒绝、重复提交、通用状态入口保护与反馈版本绑定测试。审阅决定后核对任务、订单、反馈及时间线一致，核验旧预览授权失效。
4. **保留 LF-044 来源绑定和权限边界。** 在合成环境验证批准候选摘要与 `LENSFLOW_SOURCE_SHA256`、`STAGING_AUTH_SOURCE_SHA256`、`AUTH_CONTINUOUS_SOURCE_SHA256` 相符。已批准的管理员客户投影另须验证其独立来源绑定与可信身份前提。覆盖来源不符拒绝、普通客户 scope、会话撤销、历史账号归属、旧登录兼容及 OTP 消费。发送和兑换只用测试替身。
5. **验证切换时允许的写入。** 逐项覆盖声明继续服务的旧客户端接口，核对旧预约到统一登记的映射、UUID 稳定性和租户边界。若允许旧接口产生需补录的预约，先验证维护窗口、补录幂等和切换前后对账。含服务登记或 Logo 的 g1 合成库继续拒绝破坏性降级。
