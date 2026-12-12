# 主机资源观测

本轮未采样：总量/可用内存、Swap活动、CPU/load/runqueue/PSI、I/O、磁盘/inode、进程及原业务峰值均没有新观测。历史快照独立列示，不作为当前预算。

未来仅按批准范围一次有界读取uptime、限定/proc/meminfo、free -m、/proc/pressure/{memory,cpu,io}、df -m /、df -i /和明确限定进程摘要。不得安装软件、后台采样、全盘du/find、递归扫描或快速循环。单次可用内存不能替代业务峰值；未批准持续观察不创建15分钟任务。

compare_host_snapshots复用S1-R预算工具，拒绝过旧、无来源/时区/采集时间/成功退出码的输入，也拒绝将历史或SYNTHETIC输入当作新鲜测量。即使模拟完整数据满足门槛，输出也只是本地输入审查，不是真实主机验收或部署授权。

当前RESOURCE_BASELINE_REQUIRED，safeConcurrency=null，REMOTE_LOAD_TESTS_DISABLED。没有读到Swap活动不等于Swap无活动，因为本轮没有执行检查。
