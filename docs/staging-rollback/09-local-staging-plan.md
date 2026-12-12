# 本机 Staging最小工作包

定位LOCAL_DEVELOPMENT_STAGING。本轮只完成源码/策略/工具，未启动服务或数据库。PATH发现Python/Ruff，未发现docker/podman/pg_ctl；这不证明软件未安装，Docker engine与本机PG实例能力仍未验，见local-tool-availability.json。

下一阶段先核对本机容量、现有开发服务、Docker/PG真实路径与独占归属，再创建全新命名空间、数据库角色/库、媒体/缓存和忽略的密钥目录，不复用旧runtime或远端资源。默认单worker、小连接池、PG不发布宿主端口、代理仅127.0.0.1，外部微信/SMS/通知关闭。

构建链为：审查确定性source清单/算法 → 白名单上下文与49-wheel依赖清单校验 → 独立本机builder离线构建 → 新独占数据库实际迁移 → health/ready与少量合成业务/MediaGrant验证 → 再单独安排有界PG并发。构建、迁移、运行、并发分别记录，不用pytest替代Docker实渲染或运行验收。

旧B含跨平台Path排序缺口，C未适配旧启动器，不能直接启动。下一阶段需实现审查后的新入口/版本清单绑定，而不是给旧包重写source标识。所有临时数据与进程需准确owner/路径/端口，清理只能明确归属，不做通用删除。

本机方案不能自动满足微信合法公网HTTPS；电脑离线则服务不可用。不启用公网隧道、不改客户配置，不将开发CA装作公信证书。真实跨网络访问另批；本机验收通过也不等于S2真机联调。
