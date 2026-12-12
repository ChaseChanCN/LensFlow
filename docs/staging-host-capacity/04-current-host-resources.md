# S1-Host-Capacity — 本轮宿主实测

| 指标 | 本轮实测 |
|---|---|
| 连接窗口 | 2026-10-25 22:38:12–22:39:27 Asia/Shanghai |
| 资源样本 | 13 个，5 秒间隔，覆盖 59.998 秒 |
| vCPU / RAM | 2 / 1613.09 MiB |
| MemAvailable | 598.20–640.46 MiB |
| CPU Busy 区间 | 61.62%–71.97% |
| CPU PSI some avg10 | 5.20–13.24 |
| Swap / OOM | 使用 0；swap in/out 和 OOM 增量 0 |
| 根盘总量 / 可用 | 39.01 / 7.52 GiB |
| Inode 空闲 | 83.46% |

数据类型 MEASURED。完整 Cached/Buffers、Swap、load、三类 PSI、CPU ticks、根盘与 inode、两次 bounded RSS/PSS 见 host-observations.json。两个时间点没有发现匹配 dockerd/containerd/docker-proxy 的 comm；不是 Docker 或残留不存在的证明。本轮未查 Socket、容器或 Volume。

13 个样本的可用内存全部低于 832 MiB、CPU 区间全部超过既有 50% 门槛，CPU PSI 均超过 5。维持 HOST_RESOURCE_ADMISSION_FAILED；60 秒不代表全天峰值。
