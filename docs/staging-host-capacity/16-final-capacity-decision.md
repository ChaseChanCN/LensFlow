# S1-Host-Capacity — 最终容量决策

首选独立LensFlow Staging ECS，2核4GiB/80GiB为有条件询价起点；备选原ECS4核8GiB。当前旧规格禁止继续部署。没有真实报价时不选最低价，也不购买更高价配置。

本轮取得VERIFIED_NATIVE_SSH、VERIFIED_HOST_IDENTITY、VERIFIED_HOST_RESOURCES（仅60秒窗口），形成条件性CAPACITY_RECOMMENDATION_READY。整体PARTIAL_ACCEPTANCE / RESOURCE_BASELINE_INCOMPLETE；原业务功能、长期峰值、磁盘增长/恢复点、真实费用和可变配/库存均缺证。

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


| 方案 | CPU/RAM | 隔离与容量判断 | 费用 | 停机风险 |
|---|---|---|---|---|
| A 原 ECS 升配 | 2 核 / 4 GiB | 原业务共享；模型高端超过 4 GiB，CPU争用仍在；条件性候选，不首选 | PRICE_NOT_VERIFIED | 需核实变配及重启流程 |
| B 原 ECS 升配 | 4 核 / 8 GiB | 共享但 RAM/CPU 余量候选更宽；I/O、恢复点和峰值仍需核实 | PRICE_NOT_VERIFIED | 有原业务维护风险 |
| C 独立 ECS | 2 核 / 4 GiB 起始、80 GiB 磁盘候选 | 隔离原业务；串行导入、运行前测量；4 GiB 高端模型处于边界 | PRICE_NOT_VERIFIED | 无需主动停止原业务 |


| 必答问题 | 实际结论 |
|---|---|
| 1. 原网站真正健康？ | NOT_VERIFIED：无确认域名和HTTP/TLS功能证据。 |
| 2. MySQL安全只读检查？ | 未执行SELECT1；只有mysqld运行元数据。 |
| 3. 邮件正常？ | NOT_VERIFIED：Postfix/Dovecot状态不等于邮件功能。 |
| 4. 当前RAM/CPU/Swap/磁盘？ | 1613.09MiB，可用598.20–640.46MiB；CPU61.62–71.97%；Swap0；根盘空闲7.52GiB。 |
| 5. 24h/7d峰值？ | 未获得，PRODUCTION_PEAK_NOT_VERIFIED。 |
| 6. 旧机缺多少？ | 832MiB瞬时门槛最多差233.80MiB；总需求未知，不能把此数当升配量。 |
| 7. 只加RAM够？ | 不能证明；本轮CPU/PSI繁忙，I/O长期峰值未知。 |
| 8. 云盘够？ | 当前空闲7.52GiB，规划新增17.44GiB，未含原业务增长；不能批准导入。 |
| 9. 旧机可直接变配？ | NOT_VERIFIED：账户规格/地域/库存/限制未取得。 |
| 10. 2核4GiB合理？ | 独立机有条件起始候选；原机共享不首选。 |
| 11. 4核8GiB优势？ | 共享CPU/RAM候选余量更大；不证明性价比或I/O安全。 |
| 12. 独立机更适合？ | 首选隔离方案；4GiB容量须新机实测，必要时比较独立8GiB报价。 |
| 13. 三方案费用？ | 全部PRICE_NOT_VERIFIED；费用项及同口径询价表已备齐，无虚构金额。 |
| 14. 优惠失效风险？ | 有条件风险；当前活动资格未知，需核对变配后续费规则。 |
| 15. 重启/停机？ | 原机可能需要停止或重启，依计费与实例流程；未授权执行。 |
| 16. 原业务影响？ | 共享变配涉及网站、MySQL、邮件、SSH与任务中断/恢复点风险。 |
| 17. 哪种易回退？ | 未承载生产的独立Staging最简单；销毁/恢复仍需批准。 |
| 18. 哪种适合HTTPS？ | 独立机有独立网络/证书边界，未来更合适；本轮不改DNS/证书。 |
| 19. 下一阶段授权？ | 云账户只读/业务Level1；精确购买或升配批准；部署Level3与DNS/ACME另批。 |
| 20. 最终推荐？ | 首选独立2核4GiB+80GiB起始询价候选；备选原机4核8GiB，均需真实报价及准入。 |

新增工具/文档和实际测试见evidence/test-results.json、changed-files.json。V2源码与四镜像重新核验、历史49/117文件封印通过；不复述旧637项为本轮运行。发生过Windows测试夹具误导入Linux pwd模块的8项本地失败，已改为只测试纯函数AST；未修改远端程序/授权模板，未影响实际SSH。

完整机器证据位于本目录evidence/，evidence-sha256.json自排除。单次连接已关闭且预算用尽。本轮没有付费、停机、云资源变更、镜像重建/上传、服务修改、Docker操作、DNS/ACME或远端部署；两个客户端保持只读。停止于条件推荐，等待具体资源资料及独立批准。
