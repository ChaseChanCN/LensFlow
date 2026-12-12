# S1-Build — 基础镜像

保持S1-RD固定的官方postgres16/nginx摘要。存在本地Engine并通过预算后才可按摘要拉取并检查linux/amd64/RepoDigest。无Engine时不伪造镜像或获取性。PG默认不发布端口；新uid70专属卷初始化与Nginx uid10001只读/tmp权限必须实测。原共享服务器的PG/Nginx没有访问。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
