# S1-Host-Capacity — LensFlow运行预算与可复用交付

复用 `artifacts/staging-build/docker-ready-20261024-01/delivery/` 和 `artifacts/staging-deploy-v2/local-import-adapter-01/`，以及 deploy/staging-deploy-v2/offline-images.yml。应用 Source `318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`，linux/amd64。

| 归档 | 字节 | SHA256 |
|---|---:|---|
| images/lensflow-api.oci.tar | 165294080 | `e059d0ed9948b40a3b44a5a3958fce8a76bf16c46519a8a59db2a9ded97f8b57` |
| images/lensflow-api.docker.tar | 165295104 | `d10bba7da6b8fa24b2527c159d1797b43e441d016f05b42a9e95ad02a5c30f10` |
| images/postgres16.docker.tar | 116749312 | `f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3` |
| images/nginx.docker.tar | 26977280 | `634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6` |

冻结配置：单Worker，连接池2+0，PG max_connections=12；API256、PG160、proxy32 MiB，合计448 MiB容器上限。上限不是峰值测量，也不涵盖daemon/containerd与宿主。迁移和镜像导入的宿主峰值UNKNOWN。

此前本地真实PG16.15迁移32表、36次HTTP/CAS409/正式Delivery/私有MediaGrant下载证据复用，本轮未重跑。不能把本地闭环成功当作当前服务器已部署。每次目标机变更后仍须离线导入校验、独占Volume、owner/DB身份门禁、真实迁移和少量HTTP验收。
