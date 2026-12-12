# S1-R 本地低资源候选

状态：`LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED`。没有当前主机测量、镜像构建或运行验收，不能据此宣称服务器安全或服务已恢复。

这是旧 `deploy/staging/compose.staging.yml` 的审查用 override，不是独立可启动的 Compose。没有提供远端执行器。后续须单独获得 LEVEL 3 部署授权并核实 Docker 路径、资源归属、实际运行版本、备份、原有服务和实测预算；不得直接复用旧 `staging.py` 的启动/迁移流程作为事故恢复入口。

候选将 API 改为单 worker、连接池 1+0，并降低 API 内存上限；PG 查询内存和连接上限显式限定；三个服务降低探针频率并关闭自动重启，限制 CPU 和 Swap，缩小轮转日志。降低限额可能导致容器更早 OOM、健康检查变慢或吞吐下降。配置总内存上限由 512MiB 改为 448MiB，不代表实测节省 64MiB。tmpfs、PG shared_buffers 和被 cgroup 计费的页缓存在相应内存限额内，不应重复相加。

原有回环监听、内部网络、非 root/只读、owner/source 标签、JWT、MediaGrant、外部渠道禁用、持久卷及数据库约束全部由原模板继承。不更改 Production Compose，不调整原网站、MySQL、邮件或宿主 daemon，不新增服务或公开端口。磁盘媒体/缩略图卷暂不声称存在硬配额；先度量，再制定单独、经过批准的清理和配额方案。

后续启动顺序为：原服务健康与资源基线 → 归属/备份/版本 → 获批操作 → 必要 PG → 单 worker API → 回环 proxy → 有界健康/只读业务检查。单阶段观察不合格即暂停，停止或回滚也需要相应具体授权。配置回退不包含数据库降级、Volume 删除或覆盖恢复。

源候选由 `python -m scripts.staging_recovery.package_candidate` 在本地生成独立清单和归档，拒绝覆盖。新 source SHA 按归档中所有常规文件的排序路径 + NUL + 内容计算，算法为 `S1R_CAPSULE_SOURCE_V1`，与旧 S1 的四目录哈希不同；不能直接填入旧 S1_SOURCE_SHA 启动器。未来正式部署前必须实现并审查能识别该清单及 override 的入口，并完成离线构建/配置验证。旧两个 SHA 及历史归档不变。
