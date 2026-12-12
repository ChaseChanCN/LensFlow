# 发布安全门禁

本轮不是生产发布。源码/镜像/迁移/HTTP/本地TLS是分别验收的等级，不能相互替代。生产.env、DNS、媒体、数据库、密钥和主机公网服务均不在授权变更中。

preflight、资源label/OID/comment、只读/非root、外部通道关闭、请求体预算、无公开媒体/授权query是门禁。错误不会自动回退Mock或伪造手机号。OpenAPI在Staging网络关闭，可离线从同版本源码导出契约。

当前整体 PARTIAL_ACCEPTANCE，公网与客户端Live BLOCKED。SSH最终控制、PG16额外批次、设备、真实认证/协议及长期运维仍见 blockers.json。不能因本地TLS链路成功升级为PUBLIC_HTTPS或Production Ready。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。
