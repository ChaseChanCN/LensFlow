# 事故假设与证据要求

结论：根因 `NOT_VERIFIED`。SSH banner 超时与用户报告的卡死是已记录的观察；时间相近不能证明因果。本轮不连接服务器，以下日志均未补采，不给出概率或“已确认 OOM”的结论。

| 假设 | 现有事实/观察 | 尚缺的区分证据 | 当前判断 |
|---|---|---|---|
| H1 内存压力/OOM | 历史主机总内存1613MiB；原服务与S1/额外测试有重叠 | 前一次启动的内核/OOM日志、cgroup memory.events/peak、宿主与进程曲线、Swap in/out | HYPOTHESIS；未证实OOM，缺日志也不能排除 |
| H2 CPU/调度压力 | API双worker，测试有数据库竞争；三个常驻容器未显式限CPU | CPU/load/runqueue/PSI、容器throttling、进程数、SSH调度情况 | HYPOTHESIS |
| H3 磁盘/文件系统/I/O | 初始根分区40G，可用7.6G，使用80%；后续有镜像/数据库/日志写入 | 事故时df/inode/iowait、块设备/内核错误、PG写入错误、日志增长 | HYPOTHESIS；不能用初始余量证明事故时正常 |
| H4 网络/SSH异常 | TCP连接后等待banner超时，未发送认证凭据 | 控制台、sshd有限日志/连接限额、网络过滤与主机调度证据 | HYPOTHESIS；不是密钥错误或防火墙的既定证明 |
| H5 独立daemon干扰 | 独占Docker目录/socket，关闭iptables与转发管理；daemon无已证实父级资源预算 | daemon/cgroup状态、容器退出/OOMKilled/重启计数、CPU/内存及有限日志 | HYPOTHESIS；目录隔离不等于资源隔离 |
| H6 原有服务竞争 | 原网站、邮件、MySQL等与S1同机；初始端口处于监听 | 原业务峰值、服务状态、事故前后曲线、业务可用性 | HYPOTHESIS；不归咎于原业务 |
| H7 多因素 | 前述机制可能交叠，强制重启可能丢失部分易失记录 | 多源时间线及相互印证 | MULTI_FACTOR_POSSIBLE；不是根因结论 |

现有S1对这台共享小内存主机的资源风险评估不足。额外测试容器的memory/CPU限制约束自身，不能约束它向PG主容器施加的查询负载，也不能约束daemon、宿主缓存和原服务。该工程缺陷成立，服务器卡死的具体机制仍待证据。

用户报告重启后：服务是否恢复、数据是否完整、测试容器是否退出均 `NOT_VERIFIED`。后续优先保存前一次boot日志和供应商曲线；若日志不持久，不将“未找到”解释成“未发生”。
