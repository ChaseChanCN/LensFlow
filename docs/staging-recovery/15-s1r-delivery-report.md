# S1-R 交付报告

最终决定：`RECOVERY_PLAN_COMPLETED`。同时保持 `REMOTE_FROZEN`、`REMOTE_STATUS_NOT_VERIFIED`、`DEPLOYMENT_NOT_AUTHORIZED`。本轮仅本地工程和分析，没有恢复服务器或部署服务。

## A. 事故摘要

用户报告S1操作后服务器卡死并已强制重启。既有证据记录SSH等待banner超时，PG16额外测试的退出/日志未取回。主机小内存、原业务与S1重叠、额外测试增加负载是已知风险；本轮此前的资源评估不足，不能排除相关影响。OOM、调度、I/O、网络/SSH、daemon和原服务竞争都未获根因证据。根因 `NOT_VERIFIED`，不将相邻事件当作因果。

事故时曲线、前次boot内核/OOM/cgroup记录、额外测试最终结果、重启精确时间及重启后业务状态均缺失。时间线未知项明确标为 `TIME_NOT_VERIFIED`；唯一明确的SSH观察时点来自原timeUTC，冻结记录时间不冒充重启时间。见01、02及机器时间线。

## B. 历史验收与版本

冻结校验165项历史证据及5个冻结引用全部匹配，含两个原归档；旧报告、失败、超时及清单未改写。S1已有698通过/159跳过、PG专用173通过、新增PG18 28通过、PG16迁移、HTTP与本地TLS各53次业务请求、合成6MiB JPEG源/下载SHA相同、新scratch恢复通过。这些是对应历史执行的证据，不能证明强制重启后的状态；PG16额外并发仍未核实。

| 版本 | Source SHA | 证据边界 |
|---|---|---|
| 重启前实际部署 | `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305` | 构建/迁移/HTTP/本地TLS历史通过，当前远端版本未知 |
| 旧本地安全候选 | `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5` | LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED |
| 本轮S1-R候选 | `637f05870d8395fac538daea8738bcc39aaddea2e9bfa3ce307a38b730305966` | VERIFIED_SOURCE/UNIT；LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED |

本轮归档 `artifacts/staging-recovery/lensflow-s1r-candidate-637f05870d83.tar.gz`，345730字节，包SHA256 `be6fc6d7a620e91a93c65fbf48ecc5539f646db7d8d7c3bddb548838887288da`。算法 `S1R_CAPSULE_SOURCE_V1` 与旧四目录哈希不同；旧启动器不兼容，未来部署入口仍须独立实现和审查。初始本地capsule及清单也保留为superseded，均未构建部署，不覆盖97d8历史。

## C. 资源风险

主机初始1613MiB内存、available590MiB、Swap1024MiB且当时used0；原业务峰值未知。常驻API/PG/proxy上限512MiB，加额外审计为768MiB；这不是完整宿主用量。tmpfs、PG缓冲和cgroup缓存不重复加总，但daemon/内核/原网站/MySQL/邮件/SSH及峰值仍需独立预算。CPU限制只约束相应容器，不能约束测试给PG造成的负载。

候选仅将常驻上限改为448MiB，单worker/池1+0、显式PG连接和查询预算、CPU/Swap限制、较低探针频率、日志轮转及无自动重启。不编造节省比例，较低上限也可能更早容器OOM或降低吞吐。没有实测业务峰值和当前资源，工具返回 `RESOURCE_BASELINE_REQUIRED`，不生成安全并发，远端压力测试 `REMOTE_LOAD_TESTS_DISABLED`。

## D. 远端状态

没有新的远端授权。本轮未连接SSH、未访问控制台、未执行远端命令、未查询DNS、未操作Docker/数据库/服务。`remote-status.json` 为 `NOT_CHECKED_FROZEN`；Docker、PG、原网站/邮件/MySQL、额外测试容器、数据完整性、当前运行SHA全部 `NOT_VERIFIED`。不能声称已恢复、已清理或数据库无损。

## E. 恢复设计

先控制台与原业务，再实测资源、独占daemon/准确容器、DB与卷归属、实际运行版本。满足后分别申请具体LEVEL 2恢复或LEVEL 3部署，再逐阶段低负载health/ready与只读业务；前七阶段通过后才可提出单批受限闭环。出现原服务异常、资源压力或控制失稳就停止新增操作，不自动kill/restart。

备份要核对当前状态和可恢复性。恢复仅新空白独占scratch/卷，回退镜像配置与回退数据分离；不覆盖原应用库、不降级、不删未知卷或测试库。三个授权级别独立，只读授权不包含停止测试容器。现在尚不足以批准具体恢复变更，下一步只能在新LEVEL 1授权后核对事实。

## F. 本地工程与测试

实际新增范围为 `scripts/staging_recovery/`、`deploy/staging-recovery/`、本交付目录及 `artifacts/staging-recovery/`。后端业务代码、Production Compose、旧S1模板和所有历史证据不修改，微信/鸿蒙只读。新增工具包含冻结审计、时间线、资源预算、源码谱系、Docker/DB身份、授权计划、脱敏、配置静态检查、本地确定性归档和create-only交付封存；没有远端执行器。

最终新增安全用例131通过/1跳过，既有操作门禁18通过；lint/format/14文件语法与候选成员哈希通过，实际CLI对缺基线/无授权均exit2。Windows实际符号链接权限项跳过，模拟拒绝覆盖通过。详细命令、日志、退出码、限制见12和 `evidence/tool-test-results.json`。

工作区前后快照、实际新增清单、保护工程校验及最终新证据SHA见 `workspace-before.json`、`workspace-after.json`、`changed-files.json`、`protected-roots.json`、`scope-verification.json`、`evidence-sha256.json`。最终封存门禁必须通过，不能仅凭本文宣称保护结果。

## G. 阻碍

缺远端只读授权与当前状态、事故日志、资源峰值、原服务验收、数据完整性、实际运行版本。公网 `lensflow.icu`/Let's Encrypt仅登记意向，DNS控制/解析、原站点、80/443、访问范围、密钥/数据保管及LEVEL 3未落实。真实微信/鸿蒙设备、合法身份与HTTPS联调仍独立未验，本轮不改客户端。

## H. 交付决定

`VERIFIED_FROZEN_EVIDENCE`、`VERIFIED_LOCAL_ANALYSIS`、`VERIFIED_LOCAL_TOOLS`；总体 `RECOVERY_PLAN_COMPLETED`。`REMOTE_READONLY_VERIFIED`、`REMOTE_RESOURCE_OWNERSHIP_VERIFIED`、`DATABASE_INTEGRITY_VERIFIED`、`EXISTING_SERVICES_VERIFIED`、`RECOVERY_COMPLETED`均不成立。

本轮停止，不申请证书、不恢复/清理/部署。下一步由用户另行明确LEVEL 1范围，先确认原业务和主机，再形成具体恢复操作申请。15份文档01–15与evidence/共同构成本次离线交付。
