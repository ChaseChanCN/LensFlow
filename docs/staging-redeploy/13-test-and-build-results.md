# S1-RD — 测试与构建

生成于 2026-10-24T10:00:32.204651+00:00。

最终实际命令、退出码、日志SHA和计数见evidence/test-results.json，原始日志保留。新工具测试与旧S1R/R2/RB/操作员单测均为合成输入，不连接服务器。后端全量用例用临时SQLite隔离。首次误包含PG专项目录在收集阶段因导入失败退出，未执行PG用例，已改为unit_tests；不再启动额外PG审计。Lint与内存AST编译另见local-validation.json。镜像构建未执行。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
