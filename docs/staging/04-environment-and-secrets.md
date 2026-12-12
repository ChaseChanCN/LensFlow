# 配置与密钥

模板 deploy/staging/.env.staging.example，真实文件在被忽略的 .runtime/<namespace>/env。init 生成独立随机 DB/admin/JWT，不使用示例值；应用使用实际 DB_PG_*、STORAGE_TYPE、STORAGE_LOCAL_PATH。

preflight 拒绝 production/未知命名空间、错误角色/库/marker、弱或复用密钥、外部环境覆盖、源码/构建上下文漂移和离线 wheel 变更。stage-source 只在验证资源归属后记录新的 source SHA；不自动迁移。

SMS、WeChat、legacy password、通知均关闭，CORS为空，OBS不启用。真实服务器密码只用于操作连接，未写入工程或证据。SSH host key 首次采用 TOFU 固定，没有独立带外核验。没有读取现有服务器的生产证书私钥或生产 .env。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。
