# 事故原因复核

结论仍NOT_VERIFIED。本轮没有新增事故窗口证据，不能将S1-R的假设升级为根因。已知历史观察为SSH banner超时，用户报告卡死及强制重启；S1在共享小内存主机追加负载的资源评估不足。具体机制未证实。

| 假设 | 所缺证据 | R2结果 |
|---|---|---|
| OOM/内存压力 | 前一boot内核、cgroup事件/peak、Swap及内存曲线 | OOM_EVIDENCE_UNAVAILABLE |
| CPU/调度 | 事故窗口CPU/runqueue/PSI/throttling | NOT_VERIFIED |
| 磁盘/I/O | 余量/inode/PSI/内核及PG I/O错误 | NOT_VERIFIED |
| SSH/网络 | 有界sshd记录、连接限制、控制台连通性 | NOT_VERIFIED |
| 独立daemon | 状态、退出/OOMKilled/重启数、限额和日志摘要 | NOT_VERIFIED |
| 原服务竞争 | 原业务与S1时段重叠的实际资源曲线 | NOT_VERIFIED |

离线评估器只接受来源/时间/覆盖窗可校验的分类事件，不接受原始日志。没有可信事故窗口时，即使输入含OOM事件也不认定它支持本次事故；满足时间条件也只标EVIDENCE_SUPPORTS_HYPOTHESIS_IN_INPUT，不自动确认真实根因。日志缺失不输出NO_OOM_OCCURRED，空窗口只说明检查窗口未观察到事件。

历史指标未采集保持HISTORICAL_METRICS_UNAVAILABLE。多因素仍只是可能性，不能把若干猜测拼成已确定原因。
