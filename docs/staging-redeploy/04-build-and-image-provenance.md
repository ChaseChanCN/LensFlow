# S1-RD — 构建与镜像

生成于 2026-10-24T10:00:32.204651+00:00。

Windows真实安装位置、服务及 Ubuntu WSL 检查未发现可用Docker/Podman/BuildKit/nerdctl或Socket。LOCAL_BUILDER_UNAVAILABLE；未安装软件、未回退服务器构建。源码包与49wheel离线上下文真实生成核验；没有镜像、没有新OCI digest或image ID。build_local.py实现了明确本地socket、离线构建、image inspect、镜像内源码复算和导出入口，但本轮未运行。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
