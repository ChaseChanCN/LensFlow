# S1-Deploy-V2 — 宿主资源准入

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

当前RAM、MemAvailable、Swap、PSI、CPU、磁盘、inode、原服务峰值、Docker daemon开销及导入峰值均无新观测，RESOURCE_BASELINE_NOT_VERIFIED。未取得VERIFIED_RESOURCE_ADMISSION，也不把未知状态写成实测容量不足。

保留832MiB最低MemAvailable、原服务峰值+daemon+余量+导入/运行峰值模型；448MiB仅容器上限合计。原模型要求有界有效采样和峰值证据，不能以单点空闲值或Swap替代。

任务中引用的S1-RD历史710.39–713.78MiB可用、CPU61.21%、根盘7.52GiB是旧短窗口，未用于本轮准入。无当前数据，无法给出准确升级容量或内存缺口；不关闭原业务腾资源。共享主机压测保持禁用。
