# 低资源 Staging 设计

状态：`STAGING_LOW_RESOURCE_PROFILE` / `LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED`。仅本地静态YAML与工具验收；未执行Docker/Compose、镜像构建、当前主机资源测量或部署。

| 项目 | 历史配置 | 本地候选 | 目标与风险 |
|---|---|---|---|
| API | 2 workers，320MiB，池2+1/worker | 1 worker，256MiB，池1+0，CPU0.5/PIDs64 | 减少进程与潜在连接；吞吐下降，较低限额可能更早容器OOM |
| PG16 | 160MiB，24连接，shared_buffers32MB，work_mem未显式配置 | 160MiB，12连接，work_mem1MB，maintenance_work_mem16MB，max_parallel_workers0，CPU0.5 | 限制查询峰值与连接；排序可能更多落盘，不能断言实际峰值 |
| Nginx | 32MiB，128连接，CPU未显式限额 | 32MiB，CPU0.25 | 保留header-only私有媒体；不扩展业务并发 |
| 探针 | DB/proxy5s，API10s | 均30s，3次重试，start_period30s | 减少探针进程与数据库连接；故障发现更慢 |
| 日志 | 每服务5MiB×2 | 每服务2MiB×2 | 限制容器日志磁盘占用；daemon日志和持久数据仍需独立策略 |
| 重启/Swap | restart与memswap未显式配置 | restart=no，memswap=mem_limit | 避免重启风暴和容器Swap放大；宿主Swap状态仍需独立确认 |

三个常驻容器历史内存上限为512MiB；加额外审计容器为768MiB。候选常驻上限448MiB。API64MiB/proxy16MiB tmpfs、PG shared_buffers、cgroup计费页缓存包含于相应容器上限，不能重复相加。媒体及缩略图卷是磁盘持久卷，没有硬容量配额；页缓存也不能当作零成本。migrate/构建/额外测试不在448MiB常驻预算内，禁止同时运行。

初始审计记录为总内存1613MiB、used1022、available590、Swap1024且当时used0；这是单次快照。used与available不是完整业务峰值模型，不能用两者之差推导可信并发。还缺：原网站/MySQL/邮件常驻与峰值、SSH/内核/daemon/文件缓存预算、事故时Swap与内存曲线、CPU/I/O及持续观察。

`analyze_resource_budget.py` 缺基线返回 `RESOURCE_BASELINE_REQUIRED`；不输出安全并发数，Swap不当作容量。即使模拟数据充足，也只产生 `LOW_LOAD_REVIEW_ONLY`，不授权部署，远端压力测试始终 `REMOTE_LOAD_TESTS_DISABLED`。15分钟观察窗、5分钟新鲜度、余量等是保守人工审查门槛，不能冒充这台主机实测容量。

独立override位于 `deploy/staging-recovery/`，不改旧模板或Production Compose。配置回退需明确授权；只回退匹配的应用/代理配置与镜像，不做数据库降级、Volume删除或数据覆盖。没有实测节省百分比。
