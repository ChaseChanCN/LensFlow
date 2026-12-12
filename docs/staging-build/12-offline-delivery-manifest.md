# S1-Build — 离线移交

prebuild包含V2源码清单、53依赖清单、源码tar.gz、离线上下文、Compose和必需的init-db.sh/proxy配置，env.example为空模板。SHA全列于checksums.sha256。无镜像时images.json清楚写IMAGES_NOT_BUILT，不生成空的伪OCI文件。可独立按清单验上下文，无需原宿主.cache；未来导入仍需准确镜像归档/ID/digest和新服务器准入授权。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
