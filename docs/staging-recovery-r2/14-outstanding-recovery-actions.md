# 后续动作与阻碍

| 项目 | 当前 | 后续前提 |
|---|---|---|
| LEVEL 1 | REMOTE_AUTHORIZATION_MISSING | 单独明确主机、连接、资源/类别、窗口、数量与输出范围 |
| 控制台/事故曲线 | 未采集 | 用户或获批操作员先核对，缺失窗口明确保留 |
| 原业务健康 | NOT_VERIFIED | 准确服务名/站点及用户与技术确认 |
| SSH身份 | TOFU历史pin，带外未核验 | 独立可信渠道核验后才考虑一次有界连接 |
| 主机预算 | RESOURCE_BASELINE_REQUIRED | 当前与峰值实测，不能用单次空闲值 |
| 独占Docker/额外PG16 | NOT_VERIFIED | 专用socket、准确ID/owner/state/限额/卷只读对应 |
| PG catalog/WAL/数据 | NOT_VERIFIED | 已核实容器/卷后有限只读检查，不做修复 |
| 运行版本 | CURRENT_DEPLOYED_VERSION_UNKNOWN | image/digest/source/构建清单对应 |
| 备份 | 只有历史恢复通过 | 当前备份与现场保全状态独立验证，LEVEL 1不执行dump/restore |
| LEVEL 2/3与S1-R3 | BLOCKED | 原业务、主机、归属及风险证据足以支持准确操作后再申请 |
| 公网/真机 | 不在本轮范围 | 事故恢复后另行授权，域名与证书意向不构成变更许可 |

下一步是具体LEVEL 1授权和控制台先行，不是停止测试容器、重新构建候选或部署。原业务异常则暂停S1并交负责人处理；资源不足则考虑独立环境，不牺牲原业务。本轮不自动进入S1-R3。
