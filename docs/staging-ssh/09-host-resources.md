# S1-SSH — 宿主资源

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

实测2核、RAM1613.09MiB，MemAvailable 617.03–636.07MiB；CPU忙碌率61.31%（约2秒窗口）。CPU some PSI avg10为4.96→5.87；Memory/IO avg10为0。Swap用量0，采样内SwapIn/Out与OOMKill增量均0。

根盘可用7.53GiB，inode空闲83.46%。这些是当前短样本，不是峰值/长期安全证明。

可用内存低于继承832MiB部署门槛，CPU样本和PSI也触及原模型拒绝项；原服务峰值、daemon与导入预算缺失，部署不准入。诊断自身128MiB/95%CPU等停止阈值只用于是否继续极轻只读采集，绝不代替或降低832MiB准入。没有调整Swap、关原服务或新增负载测试。
