# S1-RD — 媒体与代理

生成于 2026-10-24T10:00:32.204651+00:00。

继承已冻结的header-only GET /api/v1/customer/media约束，不改业务路由。Nginx只代理API，无私有媒体alias/root，Authorization请求头转发、禁cache/buffering、日志仅request_id/status/duration，原80/443不变。临时SQLite实际HTTP验证私有JPEG和拒绝路径；Nginx新镜像/配置运行和服务器下载尚未验证，不复用旧53次HTTP/TLS作为本轮通过。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
