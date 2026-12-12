# 当前部署版本核验

本轮未访问容器或镜像，结果CURRENT_DEPLOYED_VERSION_UNKNOWN。没有新源码包或部署候选，没有将R2工具追加视作应用发布。

| 历史版本 | Source SHA | 边界 |
|---|---|---|
| A | `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305` | 重启前构建/PG迁移/HTTP/本地TLS通过；当前是否运行未知 |
| B | `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5` | LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED |
| C | `637f05870d8395fac538daea8738bcc39aaddea2e9bfa3ce307a38b730305966` | LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED；S1R_CAPSULE_SOURCE_V1，不兼容旧启动器 |

后续需对应实际container ID、image ID、immutable digest、source label、已验证构建清单、创建/重启信息及配置来源。服务能响应或标签等于A不能单独证明运行版本。缺清单或完整镜像对应则保持未知；label/image/manifest不一致为SOURCE_LABEL_INCONSISTENT，阻断依赖该版本的后续检查。

本地版本投影验证字段对应，但明确manifestAuthenticityVerified=false、runningVersionVerified=false，不能把自填JSON变成真实部署证明。发现仍运行A不自动替换；未运行B/C符合其历史未部署状态，不构成部署授权。三个版本及原归档保持不变。
