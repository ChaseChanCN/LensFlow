# 事故时间线

仅依据冻结文件。排序为材料叙述顺序，不推算事件发生时刻或因果。没有原始事件时间戳时使用 TIME_NOT_VERIFIED；不使用文件名或mtime推断。

用户反馈的记录时间为 2026-10-24T11:46:47.4196857+08:00，不是重启时间。patch与freeze的精确先后不能从表格顺序推出。

## baseline

既有主机与监听端口快照；不证明所有原业务健康。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/server-initial-audit.json`；目标：`host/original services`。远端：True；退出码：0；日志/材料：True；完成证据：True；清理证据：False。确定性：OBSERVATION；事故关系：`BEFORE_S1`。

## daemon

独占 Docker 环境曾建立。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/03-compose-and-container-design.md`；目标：`/opt/lensflow-staging-s1-20261024`。远端：True；退出码：NOT_RECORDED；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`BEFORE_INCIDENT`。

## pg16-migration

PG16 空库迁移到 c9d1e3f5a767，OID16385。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/server-migration-retest.json`；目标：`owned PG16/application DB`。远端：True；退出码：0；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`BEFORE_INCIDENT`。

## http

HTTP 业务链53请求完成；早期失败仍保留。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/server-workflow-http-final.json`；目标：`owned API/proxy/PG16`。远端：True；退出码：0；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`BEFORE_INCIDENT`。

## tls

显式CA本地TLS业务链完成；不代表公网HTTPS。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/server-workflow-tls-final.json`；目标：`owned loopback TLS`。远端：True；退出码：0；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`BEFORE_INCIDENT`。

## restore

独占新scratch恢复通过，原库未覆盖。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/server-restore-fresh-retest.json`；目标：`owned scratch DB OID17406`。远端：True；退出码：0；日志/材料：True；完成证据：True；清理证据：True。确定性：FACT；事故关系：`BEFORE_SSH_FAILURE`。

## pg16-extra

额外受限测试容器启动的历史记载；最终结果未取回。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/06-postgresql-concurrency.md`；目标：`lensflow_s1_7559cb5ce249331c-pg16-audit-01`。远端：True；退出码：NOT_RECORDED；日志/材料：True；完成证据：False；清理证据：False。确定性：OBSERVATION；事故关系：`BEFORE_SSH_FAILURE_REPORTED`。

## ssh-timeout

TCP后等待SSH banner超时；未发送凭据。时间：`2026-10-23T18:38:34.512040+00:00`。

来源：`docs/staging/evidence/ssh-banner-retest-02.json`；目标：`8.138.5.87:22`。远端：True；退出码：NOT_RECORDED；日志/材料：True；完成证据：False；清理证据：False。确定性：OBSERVATION；事故关系：`FAILURE_OBSERVATION`。

## user-report

用户报告服务器卡死。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/freeze-20261024-after-user-reboot.json`；目标：`host`。远端：False；退出码：NOT_RECORDED；日志/材料：True；完成证据：False；清理证据：False。确定性：OBSERVATION；事故关系：`REPORTED_AFTER_PRIOR_OPERATIONS`。

## user-reboot

用户报告已强制重启；重启时刻及效果未核验。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/freeze-20261024-after-user-reboot.json`；目标：`host`。远端：False；退出码：NOT_RECORDED；日志/材料：True；完成证据：False；清理证据：False。确定性：OBSERVATION；事故关系：`ORDER_VS_SSH_TIMESTAMP_NOT_VERIFIED`。

## freeze

用户要求冻结，远端待后续复核。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/freeze-20261024-after-user-reboot.json`；目标：`all remote operations`。远端：False；退出码：NOT_RECORDED；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`AFTER_USER_REPORT`。

## patch

本地上下文安全补丁；未构建部署。时间：`TIME_NOT_VERIFIED`。

来源：`docs/staging/evidence/source-only-candidate.json`；目标：`local source candidate 97d8bbc3b45c`。远端：False；退出码：NOT_RECORDED；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`AFTER_SSH_FAILURE_RECORDED`。

## seal

原证据与两个归档冻结校验。时间：`2026-10-24T11:46:47.4196857+08:00`。

来源：`docs/staging/evidence/freeze-manifest-20261024.json`；目标：`local evidence`。远端：False；退出码：NOT_RECORDED；日志/材料：True；完成证据：True；清理证据：False。确定性：FACT；事故关系：`AFTER_USER_FREEZE`。

未证实假设另列02；事故时主机/内核/cgroup曲线、额外PG16退出日志、重启精确时间、重启后服务/数据库状态均缺失。原始初次失败与超时保留，补跑通过不覆盖它们。
