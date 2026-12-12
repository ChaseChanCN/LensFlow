# 02 — 升级后 ECS 只读基线

## 结论与时效

本轮已通过一次准确批准的Windows原生OpenSSH连接采集真实远端基线，未沿用旧1.6GiB报告。开始时间2026-10-30 12:24:52 UTC（北京时间20:24:52），客户端41.5秒、固定远端程序约34.438秒，资源窗口30.01秒、7个样本。状态为VERIFIED_NATIVE_READONLY_CONNECTION / VERIFIED_BOUNDED_READONLY_PREFLIGHT。该窗口不是24小时峰值，也不是本报告更新时的新一次实时检测。

随后另获准确批准的有界诊断于**2026-10-30 17:09:41 UTC（北京时间2026-10-31 01:09:41）**复核磁盘、TLS与MySQL。该连接状态VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION，8.938秒，固定远端诊断0.238秒，无自动重试，已关闭连接，remoteStateWrites=0。下表将两次采样明确区分；磁盘以这次较新观测为准，CPU/内存仍引用较早30秒窗口。

**4个CPU已确认；OS MemTotal为15,070.648MiB，即14.717GiB。** 升级后的可见内存显著增加，但不能将实测改写为精确16GiB可用。购买规格和内存保留原因未通过云API核验。

## 身份与连接

| 项目 | 实测 |
|---|---|
| 目标 | root@8.138.5.87:22 |
| 原生客户端 | C:\Windows\System32\OpenSSH\ssh.exe |
| ED25519指纹 | SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw，严格核验通过 |
| 主机 | iZ7xvc6kgcbss4vkj304raZ |
| OS / CPU架构 | Ubuntu24.04.3 LTS / x86_64，与linux/amd64匹配 |
| 用户 / UID | root / 0 |
| boot ID | bd0a6396-67e4-4228-ab46-04ae9b6048d7 |
| uptime | 21,775.7秒，约6.05小时 |

只用一次连接，没有自动重试，连接结束已确认；没有关闭StrictHostKeyChecking或更新原known_hosts。当前boot ID和短uptime已记录，但未在这份证据中对照旧boot ID，不能断言一定因升配重启。

## 资源数据

| 指标 | 有界采样结果 |
|---|---:|
| MemTotal | 15,070.65MiB |
| MemAvailable | 13,806.06–13,831.38MiB |
| CPU平均busy | 2.47% |
| CPU PSI some avg10最大 | 0.18 |
| memory / I/O PSI some avg10最大 | 0.00 / 0.00 |
| Swap总量 / 最大已用 | 1,025.00MiB / 0MiB |
| Swap in / out增量 | 0 / 0 |
| OOM kill增量 | 0 |
| 根文件系统总量（较新诊断） | **84,151,820,288bytes，78.37GiB** |
| 根文件系统可用（较新诊断） | **47,930,671,104bytes，44.64GiB** |
| inode可用 / 总量（较新诊断） | 4,792,568 / 5,224,464 |

较新lsblk记录vda为85,899,345,920bytes（80GiB）、vda3为85,687,516,672bytes，ext4挂载于/；df总量84,151,820,288bytes，已用32,570,576,896bytes，可用47,930,671,104bytes，使用率41%。块设备容量、分区容量和文件系统可用量仍需分别预算。较早预检的vda3=42,737,843,712bytes、根文件系统39.01GiB/可用7.49GiB属于历史值，已被较新诊断取代，不能再作为当前剩余空间。

两次记录的boot ID相同。诊断resizeCommandsExecuted=false，growpart、resize2fs仅检查工具元数据、executed=false；本轮程序没有扩盘。只能确认两次观测之间容量已变化，不能将扩容归功于本程序，也不能从相同boot ID推定具体扩容操作者或执行时间。

内存和短时压力未触发旧低内存阻断，但较早读取程序明确返回deploymentAdmission=NOT_EVALUATED_BY_READONLY_PROBE、resourcePeakVerified=false。当前观测可用44.64GiB，仍须把归档、解压层、独立daemon、PG/媒体/缓存、日志和原业务冗余一起预算，不能仅凭空间增加宣布VERIFIED_HOST_CAPACITY，也不自动删除未知资源。较新诊断没有重新做CPU/内存峰值采样。

## Docker与旧残留

- docker.service、containerd.service均not-found/inactive；/var/run/docker.sock不存在。
- 历史/opt/lensflow-staging-s1-20261024/docker.sock不存在。
- /opt/lensflow-staging-s1-20261024与候选/opt/lensflow-staging-v3均不存在。
- 以上为较早预检准确检查的unit/socket/目录，较新诊断没有重查Docker；不是全盘无任何旧Docker数据或自定义daemon的证明。

未安装或启动daemon，未清理旧目录、容器或卷。原服务健康仍有TLS/MySQL/日志未确认，见03。remoteStateWrites=0，远端部署未批准/执行。

证据：evidence/preflight-plan.json、preflight-connection-start.json、preflight-result.json、preflight-grant.json及evidence/service-diagnostics-01/diagnostic-result.json。本文件更新只复核已保存证据，没有新建服务器连接。远端H部署写入仍未批准/执行。
