# 控制台主机评估

本轮 `NOT_EXECUTED_REMOTE_FROZEN`。未打开供应商控制台、未调用管理API、未获取当前主机状态或事故窗口曲线。

后续获LEVEL 1后优先由用户/授权操作员核对：实例规格、CPU数量、总内存、最后启动时间、重启事件、Swap、根盘/inode、CPU/内存/Swap/I/O/网络曲线和供应商故障事件。每份记录需来源、采集时刻、单位、覆盖窗口、是否历史曲线/单次快照及缺失窗口。事故窗口的起止时间仍需核实，不从文件名推断。

历史1613MiB RAM、MemAvailable590MiB、Swap1024MiB、根盘约40GiB/可用7.6GiB只作旧快照引用，不能填入当前测量。历史曲线未采集，状态HISTORICAL_METRICS_UNAVAILABLE；不等于供应商确认不存在记录，也不表示事故时资源正常。

当前是否具备继续SSH检查的条件 `NOT_VERIFIED`。先完成控制台和原业务核对，再决定是否有必要另批SSH范围。机器证据host-observations.json的current/console均为null。
