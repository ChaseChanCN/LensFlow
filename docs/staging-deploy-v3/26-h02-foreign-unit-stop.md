# H02实际连接：Docker unit准入停止

2026-11-01续查。这里记录已执行的H02连接结果，不是第三次部署申请或成功证明。

## 实际事实

- 用户续期引用：current-chat:user-reply:call_f5c3bdf335a44459be5079c078f1bd4f:question0。
- H02封存plan SHA：2ae755b82f4d6783658c7e05e7a0a2f8327d1a7828fdcd372b2db0c3e5e5e39e。
- deploy-start：2026-10-31 13:33:04.998958 UTC，即10月31日21:33:04北京时间。
- 持续7.234秒，hostKeyVerified/authenticated均true，connectionClosed=true，无自动重试。
- deploy-result：REMOTE_STAGE_REPORTED_FAILURE；远端SAFETY_STOPPED，reason=GUARD_FOREIGN_DOCKER_UNIT，cleanup.ownRootCreated=false。
- 没有ready握手、没有发布归档接收或LensFlow根目录创建，没有进入Engine安装、镜像导入、建库/账号、迁移或容器启动。程序和非秘密scope仅通过stdin内存执行。
- 这次**实际使用了H02部署连接**。观察连接以部署成功为前提，因此不能拿来诊断或重试。原续期窗口也已结束；不得静默延长或复用。

原始证据：evidence/remote-deploy-02/deploy-start.json、deploy-result.json及同目录原始/过期/续期grant和receipt。均保持不变。

## 错误含义及未知事项

sealed remote_guard.py的unit门禁要求三个记录完整且分别为not-found/inactive/dead。GUARD_FOREIGN_DOCKER_UNIT说明至少一个已解析记录不满足该组合。它可能是loaded但inactive、masked、active或其他不一致状态；当前结果未保留具体unit及状态。

因此不能声称“有正在运行的Docker”，也不能说unit已经确认属于哪个项目。该门禁位于foreign process/socket条件之前，故H02结果也不证明那些条件已通过。原始unit投影没有保存，不能从539项本地测试推导出服务器实时状态。

更早的只读预检只记录docker.service/containerd.service当时不存在，未查询docker.socket；旧默认/历史S1 socket缺失也不能替代当前事实。当前执行日期已到11月1日，进一步不能把10月30日的观察当作实时准入。

## 下一步准备

维持H02门禁和全部封存文件，不放宽条件、不删除/停止未知Docker。准备新的**一次只读Docker状态核查**：实际保留三个unit的允许属性、仅dockerd/containerd的进程元数据、六个固定socket的lstat结果；对安装/活动状态作记录，不先用部署门禁截断。

它不调用Docker客户端或连接socket、不读unit/daemon配置、cmdline/environ或业务数据，不安装/启动/停止/接管任何对象。组件错误独立保留部分投影，原输出和秘密不落日志。准确范围见[27](27-docker-inventory-scope.md)。新工具本地验证、plan SHA及只读范围明确批准后才连接；本文件不授予新SSH或任何部署写入。

## 只读核查准备完成

- 新程序与传输工具共用固定投影协议，实际程序的完整成功、进程权限错误及全局超时三类模拟输出均已穿过传输验证；active Docker unit会记录为事实，不被误作准入成功或提前丢弃。
- `python -m pytest scripts/staging_deploy_v3/tests -ra`：**652 passed in10.84s**；`python -m ruff check scripts/staging_deploy_v3`通过。日志artifacts/staging-deploy-v3/docker-inventory-all-tests.log、docker-inventory-ruff.log。均为本地隔离fixture，不是新远端验证。
- 远端PROGRAM13503 UTF8字节，真实Windows参数构造18953字符，小于32767；未调用SSH。
- 新独立plan：evidence/docker-inventory-01/diagnostic-plan.json，SHA **22e0af28d8e412e0f6b269cd057f1a64f3fe928ac32447479044d664ad636912**。
- 27范围SHA：34dd6391970679b842de6d97e09a390a17273bf2c662970e2a5262d35bc844a7；PROGRAM SHA：654087d4c3740652d922a1195120911478c74e852eef01aa45e65d4ff67019a7。完整模块、wrapper、入口、Python/OpenSSH、公有trust/pin及本地依赖SHA均绑定在plan。
- 新入口run-approved-docker-inventory.cmd会依据真实start标记区分本地拒绝和预算已使用；H01/H02入口及封存源代码未改。
- 本机prepare只运行一次公有known_hosts查找及SHA计算，未连接ECS；没有新grant/start/result。原H01/H02计划SHA重新确认一致，没有扩大旧授权。

下一步只提交这一次新的只读批准；核查后再按实际状态决定部署方案，不再进行无具体unit事实的部署重试。
