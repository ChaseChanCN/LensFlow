# S1-Host-Capacity — 三方案对账

| 方案 | CPU/RAM | 隔离与容量判断 | 费用 | 停机风险 |
|---|---|---|---|---|
| A 原 ECS 升配 | 2 核 / 4 GiB | 原业务共享；模型高端超过 4 GiB，CPU争用仍在；条件性候选，不首选 | PRICE_NOT_VERIFIED | 需核实变配及重启流程 |
| B 原 ECS 升配 | 4 核 / 8 GiB | 共享但 RAM/CPU 余量候选更宽；I/O、恢复点和峰值仍需核实 | PRICE_NOT_VERIFIED | 有原业务维护风险 |
| C 独立 ECS | 2 核 / 4 GiB 起始、80 GiB 磁盘候选 | 隔离原业务；串行导入、运行前测量；4 GiB 高端模型处于边界 | PRICE_NOT_VERIFIED | 无需主动停止原业务 |

技术适配性与成本分别评定。首选C，备选B，A不作为默认。没有价格时不能给出LOWEST_VERIFIED_COST；没有原业务峰值时不能给出共享主机最终准入。
