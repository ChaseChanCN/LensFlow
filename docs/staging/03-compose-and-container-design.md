# Compose 与容器设计

入口 deploy/staging/compose.staging.yml、Dockerfile、entrypoint.py。基础镜像固定 digest，49个 Linux wheel 与 requirements.lock 校验后实际使用 network=none 构建。命令、tag、source bundle 与修复前失败均在 evidence/。

API 与 Nginx 以10001运行、read-only、cap_drop ALL/no-new-privileges，只有明确临时目录和媒体/缩略图缓存卷可写。API 两 worker；PG 仅内部访问，专属 owner 无 superuser/CREATEDB。代理需要 edge 网络才能实际发布回环端口；API/DB 仍仅 internal。宿主 ip_forward=0，Docker 不管理宿主 iptables。

mem_limit 为 API320MiB、PG160MiB、proxy32MiB；临时空间64/16MiB。真实 host HTTP33829/TLS49183 只绑定127.0.0.1。源码更新使用 stage-source：保留旧上下文、数据库和密钥，代理 source label 确保配置实际重建。不能用 compose config 成功代替运行检查。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。
