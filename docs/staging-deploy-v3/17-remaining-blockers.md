# V3 当前待解决门禁（2026-11-01 更新）

**当前状态：DOCKER_INVENTORY_AUTHORIZATION_REQUIRED。** H01、H02均已分别获批并执行，部署连接预算均消耗。H01在unit解析时停止；H02修正后因GUARD_FOREIGN_DOCKER_UNIT在根目录创建前停止，实际unit状态未保留。尚未进行发布归档接收或LensFlow部署写入。详见[26](26-h02-foreign-unit-stop.md)；当前先准备新的单次只读核查，[27](27-docker-inventory-scope.md)及plan已封存，须明确批准，不能复用失败部署后的观察名额。

用户已确认本项目为lensflow.icu、HTTPS由CDN，其他项目禁止修改，并已明确批准按独立PostgreSQL继续。共享MySQL成功SQL保留NOT_VERIFIED，不再将创建共享MySQL账号或修复其他项目回环证书作为本项目实施前置。以下历史检查点保留供追溯。

已完成固定离线候选、专属Engine/socket/namespace/PG/unit与磁盘预算设计，新业务驱动已有全新本地真实PG16验收，所属容器停止、卷保留。当前652项部署/只读工具测试与Ruff通过，但不替代实时元数据。下一步仅取得三个Docker unit、目标daemon进程及固定socket的只读事实，不修改/接管未知资源；再依据结果提出具体部署决定。

## 历史检查点（已被以上用户决定更新）

最新范围澄清：本项目仅lensflow.icu、HTTPS由CDN；其他域名/项目禁止修改。实际LensFlow使用独立PostgreSQL，不依赖宿主MySQL；用户提出新建MySQL账号，但目前无可认证的管理员入口，未执行账号写入。此前三个其他项目的回环TLS结果不能提升为LensFlow CDN异常或修复任务。详见[20](20-project-boundary-and-database-clarification.md)。后续只准备本项目独立部署包，MySQL成功SQL检查仍标NOT_VERIFIED，门禁调整与部署H尚待明确批准。

1. **SERVICE_HEALTH_BLOCKED**：新一次诊断已获批并执行，预算消耗且连接关闭。三个域名的回环443均呈现同一张SAN仅imaginedragons.net、2026-09-26到期的leaf，验证错误62（名称不匹配）；这不能直接证明各域名公网路由异常。MySQL通过唯一监听socket回应1045/28000认证拒绝，说明可响应但无凭据SELECT未成功。完整既有服务门禁仍未通过，等待用户确认预期服务/验收边界；不猜密码或擅自修证书。
2. **最新磁盘已扩，精确部署预算仍需H**：同一bootId下根文件系统已成为84151820288字节，可用47930671104字节（约44.64GiB）。旧预检7.49GiB仅保留历史，不再作为当前容量阻断。诊断程序resizeCommandsExecuted=false；无法据此确认由谁/何时扩盘。三份Docker归档总309030912字节，精确H仍须包含Engine、解压层、导入临时空间、PG/media/cache/logs和原服务保留空间。
3. **Engine及H范围未定**：默认与历史socket、旧S1目录均未发现；不能默认存在可用Engine，不能未经批准全局安装。独立daemon/socket和必要的恢复方式须写入精确H申请。
4. **REMOTE_AUTHORIZATION_REQUIRED**：H尚未获批；远端上传、导入、PG/API/Nginx、迁移、Smoke/业务及隧道浏览器测试均未执行。不是服务器已部署成功。

已完成的独立前置工作：当前源码/新镜像与归档、真实本地PG16闭环、778项隔离SQLite测试、前端build/lint、真实浏览器及本地容器持久化。不要重复历史1.6GiB诊断，也不要用本地结果替代远端证据。

用户已明确选择“先查清原服务健康”。当前等待活动域名/HTTPS入口说明及MySQL健康账号用户名（不含密码），用于冻结准确核查范围；见[下一步状态](19-existing-service-health-next-step.md)。最短后续路径：确认并实测原服务健康 → 核定Engine和精确磁盘预算 → 集中提交准确H范围 → 获批后执行上传至远端验收。远端写操作继续暂停，相关生产修复始终另行授权。
