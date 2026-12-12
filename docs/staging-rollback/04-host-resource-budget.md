# 主机资源与新增负载预算

当前CPU、总量/可用内存、Swap活动、PSI、I/O、根盘/inode及原服务峰值没有新测量；RESOURCE_BASELINE_REQUIRED，safeConcurrency=null。不用事故前1613MiB/Swap1024MiB/约40GiB根盘及7.6GiB余量代替当前值。

实测应区分容器限制与实际占用、宿主内核/daemon、文件缓存、原MySQL/邮件/Nginx/SSH和业务峰值。PG缓冲、tmpfs及计费缓存包含在对应cgroup限额内，不重复相加；Swap不当作内存容量。512MiB改448MiB只是限额变化，没有实测节省比例。

复用S1-R预算拒绝语义，新增回滚后采集时间/身份关联。单次空闲值、过旧样本、缺daemon预算、Swap活动、CPU/I/O压力或磁盘不足不能放行。没有获批观察窗，不启动持续采样。

REMOTE_STAGING_LOAD_TESTS_DISABLED：共享服务器不进行PG并发、额外PG16审计、大图分析、批量注册/下载、双worker或镜像构建压力。当前没有依据批准新增负载。资源测量即使足够也仅进入独立审批，不直接启动服务。
