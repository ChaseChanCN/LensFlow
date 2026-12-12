# LF-042 证据索引

| 文件 | 用途 |
| --- | --- |
| [canonical-before-sha256.json](canonical-before-sha256.json) | 569 个主仓冻结文件的 LF-041 与 LF-042 入口哈希。 |
| [candidate-before-sha256.json](candidate-before-sha256.json) | 493 个微信仓冻结文件的入口哈希。 |
| [source-changes.json](source-changes.json) | 本轮文件的前后 SHA256、新增文件、两仓冻结范围复核和历史报告标识。 |
| [sqlite-targeted.txt](sqlite-targeted.txt)、[sqlite-verified.txt](sqlite-verified.txt) | 修复后定向 SQLite 命令、原夹具失败和更正后的回归。 |
| [postgres-retouch.txt](postgres-retouch.txt)、[postgres-final.txt](postgres-final.txt) | 真实 PostgreSQL 行锁及事务验证记录。 |
| [wechat-client.txt](wechat-client.txt)、[web-client.txt](web-client.txt)、[lint.txt](lint.txt) | 客户端检查和静态检查。 |

修复前风险判断依据 [LF-041 冻结源码摘录](../lf041-evidence/source-excerpts.json)。完整入口、修复和剩余缺口见 [技术交接](../LF042_RETOUCH_CAS_SECURITY_CLOSEOUT.md)及[回归结果](../LF042_REGRESSION_RESULTS.md)。
