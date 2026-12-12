# 未知项与阻碍

| 项目 | 当前状态 | 解除条件 |
|---|---|---|
| 远端访问授权 | REMOTE_FROZEN / DEPLOYMENT_NOT_AUTHORIZED | 新的人类明确授权，准确级别/动作/资源/时间窗 |
| 服务器与原服务 | NOT_CHECKED_FROZEN；原网站/邮件/MySQL/SSH NOT_VERIFIED | 控制台先行及获批有界只读检查 |
| 事故根因 | NOT_VERIFIED | 历史内核/cgroup/主机与进程曲线、I/O/SSH/daemon/原服务日志印证 |
| PG16额外测试 | 结果、退出及清理 NOT_VERIFIED | 仅专用daemon上核对准确容器及有限日志，不自动stop/rm |
| 数据完整性 | NOT_VERIFIED | 归属、只读catalog、恢复/WAL错误、合成对象及备份独立证明 |
| 资源容量 | RESOURCE_BASELINE_REQUIRED | 新鲜的业务峰值/宿主/daemon预算与观测窗；不能只填估计值 |
| 远端压力测试 | REMOTE_LOAD_TESTS_DISABLED | 本轮不解除；并发验证移交本机独占环境 |
| 运行版本 | NOT_VERIFIED | 实际运行image/source与清单核对 |
| 旧本地候选97d8… | LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED | 未来独立构建/部署/运行验收，不继承旧版结果 |
| 本轮S1-R候选 | LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED | 实现并审查识别新清单/override的入口，独立构建/资源/安全验收 |
| 公网HTTPS | BLOCKED | 域名/DNS/原站点/证书/来源/保管/回滚及LEVEL 3齐全 |
| 真实微信/鸿蒙跨端 | NOT_VERIFIED | 合法身份、真实HTTPS、权限协议及真实设备；本轮客户端只读 |

本轮可以交付本地方案和安全工具；这些未知项仍阻断具体恢复动作。`RECOVERY_PLAN_COMPLETED` 不升级为 `RECOVERY_READY_FOR_APPROVAL` 或 `RECOVERY_COMPLETED`。后续先取得LEVEL 1并核对原服务，再形成具体LEVEL 2操作申请。
