# S1-RD — 运行与观察

生成于 2026-10-24T10:00:32.204651+00:00。

API1worker、pool1+0、健康检查30秒、restart=no、日志2m×2、无access log/反向代理请求凭证记录。部署前后每阶段都需原服务低频健康和宿主资源对照。当前只有约10秒只读样本，不能视为长期稳定性、容量或部署健康验收。新runtime未启动，/health和/ready未在服务器验收。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
