# S1-Build — API构建

复用V2 Manifest/源码验证/旧配方，新增deploy/staging-v2/build配方只使用53项hash锁并关闭pip字节码预编译。固定Python基础镜像，依赖安装network=none，无联网回退；User10001、只读运行参数。build_release复用本地socket规则，不使用用户未知Buildx远程实例，不push。实际执行/退出码以build-command.json为准，无日志不宣称构建通过。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
