# 部署加固与候选版本

本轮不修改原S1部署文件、Production Compose或backend app/tests。新override位于 `deploy/staging-recovery/compose.low-resource.override.yml`，配置参数/风险见03，静态验证见 `evidence/configuration-audit.json`。

保留原回环监听、内部网络、专属PG角色/卷/marker、非root/只读、cap_drop/no-new-privileges、日志投影、JWT/me、MediaGrant与数据库约束。没有开放公网、启用短信/微信/通知或更改客户端。原daemon的日志增长和父级cgroup预算仍有缺口；本轮没有编辑daemon脚本或替主机创建限制。

历史缺陷：daemon bootstrap只要求一次MemAvailable≥400000KiB，不能保护业务峰值；pg16_runner.py的“read-only”注释与实际新建/删除测试库不符；旧migrate工具和root Compose不属于恢复只读入口。冻结文件保留原样，此记录纠正解释，不借恢复任务授权重用它们。

新候选是本地可审查capsule，基于已冻结 `97d8…03e5` 归档逐成员核验，再加入新工具与override。只接受常规文件，拒绝穿越、链接、重复成员、env/私钥及未知overlay类型；新归档确定性生成、拒绝覆盖。完整SHA/包SHA和条目见 `evidence/s1r-candidate.json`。状态始终 `LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED`。

`S1R_CAPSULE_SOURCE_V1` 哈希覆盖capsule内全部排序路径+NUL+字节，不等同旧S1只覆盖四目录的哈希，不能直接替换旧S1_SOURCE_SHA。未来必须审查新的部署入口识别capsule与override，重建镜像/运行配置校验后再申请发布。现时候选不是可直接执行的恢复包。

将来加固建议：在独立builder离线核验49-wheel清单后 `network=none` 构建，避免在受影响小主机在线构建；校验镜像来源和运行SHA；测量daemon/内核预算；增加明确的磁盘配额/告警和受控日志保留；单脚本/单请求批次；不自动拉起高负载profile或迁移。每项均需资源测量和对应授权，不声称已实施或已节省某比例内存。
