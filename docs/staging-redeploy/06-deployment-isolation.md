# S1-RD — 部署隔离

生成于 2026-10-24T10:00:32.204651+00:00。

新目录意向/opt/lensflow-staging-v2，需Level3；未创建。为复用既有validate_staging，仅保留命名格式lensflow_s1_<新随机16hex>与s1-owned:<新随机64hex>，不得用旧namespace/owner/socket/data-root。新专属role/db/media/cache/volume/network/日志；无默认Docker socket；无build/pull。448MiB是稳态cap合计，不是安全证明；迁移需先于API且完全退出。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
