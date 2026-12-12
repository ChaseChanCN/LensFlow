# S1-Host-Capacity — CAPACITY_MODEL_V1

模型全部使用 MiB；1 GiB=1024 MiB。当前宿主压力占用代理值为总内存减最低 MemAvailable，即 1014.89 MiB（DERIVED）。它包含宿主整体效应，不能再叠加 MySQL/Nginx RSS。

共享主机规划区间为 3318.89–5366.89 MiB；独立主机为 2432–4096 MiB。均含 832 MiB 未承诺宿主余量；范围是 ASSUMED 敏感性分析，不是实测峰值。

当前可用内存相对 832 MiB 的瞬时缺口最多 233.80 MiB；这不是“只加这些内存即可部署”。尚须支付原业务峰值、daemon、迁移、导入和缓存预算。

| 组成 | 下界–上界 MiB | 类型 |
|---|---:|---|
| API+PG+proxy 配置上限 | 448–448 | DERIVED，非实测工作集 |
| Docker/containerd | 256–512 | ASSUMED |
| 内核/缓存新增余量 | 256–512 | ASSUMED |
| 串行导入或迁移瞬态 | 256–1024 | ASSUMED，只计一个阶段 |
| 保留宿主余量 | 832–832 | DERIVED，沿用安全门槛 |
| 原业务高峰增量（共享） | 256–1024 | ASSUMED |
| 新机 OS/基础服务（独立） | 384–768 | ASSUMED |

不将 Swap 当 RAM；不重复叠加同一 cgroup/PSS/RSS；没有 24h/7d 数据时，CPU 与 I/O 最终需求为 UNKNOWN。独立 4 GiB 高端模型已包含 832 MiB 余量，但没有额外预算余量；若实际导入/迁移或 OS 开销越界，则暂停并比较独立 8 GiB 报价，不现场压缩容器或降低门槛。
