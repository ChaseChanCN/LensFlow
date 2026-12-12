# M2-R1 远端只读预检结果

2026-11-02 12:06:46北京时间启动，单次连接已完成并关闭。主机ED25519匹配，SSH密码认证成功；远端返回 `ADMISSION_BLOCKED`，没有执行发布写入。此结果只证明固定元数据和一次只读SQL范围，不代表HTTP、CDN、备份恢复或业务验收。

| 项目 | 实测结果 |
|---|---|
| Engine | `12711407-d20e-43a0-817e-81d4f2a255e7`，符合预期 |
| Compose Project | `lensflow_s1_de6826c95049bd23` |
| Compose SHA256 | `73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f` |
| db/api/proxy | 均running、healthy，均OOM=false、RestartCount=0 |
| 当前API Image ID | `sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840` |
| 当前API Source | `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`，仍为旧版 |
| PostgreSQL | 16.15，revision `d0f2a4b6c878` |
| 应用数据库 | `lensflow_s1_de6826c95049bd23_app` |
| 数据库大小 | 9,968,663字节 |
| 数据库连接数 | 3，本次快照值，不是负载能力结论 |
| 可用管理员候选计数 | 0（active admin、邮箱非空、bcrypt密码哈希） |
| 唯一准入阻断 | `NO_EXISTING_ADMIN_PASSWORD_COMPATIBILITY` |

计数为0不等于users表为空，也不证明没有任何admin行；本次没有读取账号明细。SMS/WeChat关闭且仅管理员密码兼容时，当前不具备可验收的登录入口，故不得直接升级。

原始结构化结果位于 `m2-r1-evidence/remote-preflight-01/result.json`，连接记账位于同目录 `connection-start.json`。最多一次连接已使用，不重连、不重用grant。`remoteStateWrites=0`、`deploymentAuthorized=false`；Docker exec仅运行已批准的PostgreSQL只读事务。

本地825通过及真实PG演练、镜像发布包仍有效；最终 `STAGING_RELEASE_READY` 为 `BLOCKED_ADMIN_ACCESS`，`DEPLOYED` 为否（新版未上线）。账号策略建议见 `deploy/m2-r1/ADMIN_ACCESS_DECISION.md`。必须获得新的精确变更批准后，才可建立管理员或执行升级。
