# S1-Build — 安全回归

本轮工具回归实际计数/命令/退出码见evidence/test-results.json：503 passed, 1 skipped。覆盖ABI/Unicode/路径/源码变化、extras缺口、来源白名单、镜像层及凭据泄漏、Compose越界、Docker子进程不继承远端context/应用凭据等。无真实Engine时均不把模拟对象标为运行验证。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
