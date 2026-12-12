# System Engine资源调查实际结果与当前阻断

2026-11-01，观察时间11:55:52.896163 UTC／19:55:52北京时间。新单次连接8.953秒，指纹/认证通过，exit0，connectionClosed=true。证据evidence/engine-resources-02/diagnostic-result.json；批准引用call_a850e7de9bf346f59826003479a4068e/question0。旧engine-resources-01认证失败证据保留。

## 实际Engine身份

| 字段 | 实测 |
|---|---|
| Engine ID | 12711407-d20e-43a0-817e-81d4f2a255e7 |
| ServerVersion | 26.1.4 |
| API / Min API | 1.45 / 1.24 |
| OS/Architecture | linux / amd64（info:x86_64） |
| DockerRootDir | /var/lib/docker |
| Driver / CgroupDriver | overlay2 / systemd |
| NCPU / MemTotal | 4 / 15802720256字节（总量，不是当前可用内存） |
| Containers / Images / Volumes | 0 / 0 / 0 |
| Networks | 4，清单完整、未截断 |

候选namespace lensflow_s1_0c7fcf11b75cf206无名称/project冲突。此次未进行任何Engine写入、镜像导入、PG建库或服务启动。

## 网络与未知归属

默认网络为bridge（172.17.0.0/16）、host、none。另有：

- 名称baota_net，driver=bridge，子网172.19.0.0/16。
- ID：17e96223c2a87cdac11d7cfbd7bdd3de32c84eb2a2ebd3fbb68abd6bebad1e38。
- owner/project均null；unknownOwnershipCount=1。

不能凭名称推断归属，也不应删除/改名/重建/复用该网络。已向用户确认其是否为宝塔创建并应作为受保护既有网络；在明确保护边界前维持写入阻断。后续即使明确归属，也只记录原ID/配置指纹并监测不变，不要求为其补打owner标签。

## 磁盘预算与限制

/opt和/var/lib/docker均为device64771，可用47928385536字节，约44.64GiB，同一文件系统不能重复计入空间。三镜像归档309030912字节，满足8GiB的保守导入规划余量。

该结论不等于宿主最终准入：当前MemAvailable、CPU/PSI、原网站/MySQL/邮件/SSH状态和防火墙/转发/路由的新一轮保护基线未在本次窄范围调查中重新取得。正式Level 3生成前仍须符合用户要求完成资源与原服务准入；不把Engine MemTotal当作MemAvailable。

## 阶段状态

| 状态 | 当前结果 |
|---|---|
| SYSTEM_ENGINE_VERIFIED | VERIFIED，以上实际ID/版本/架构/socket元数据 |
| ENGINE_RESOURCE_INVENTORY_VERIFIED | VERIFIED，准确完整清单；仍有一个未知归属网络，不能据此授权写入 |
| SYSTEM_ENGINE_ADAPTER_VERIFIED | NOT_VERIFIED，仅开始本地资源基线策略适配 |
| REMOTE_DEPLOYMENT_AUTHORIZATION_REQUIRED | NOT_VERIFIED，Level 3尚未具备生成条件 |
| REMOTE_IMAGES_IMPORTED | NOT_VERIFIED |
| REMOTE_POSTGRES_VERIFIED | NOT_VERIFIED |
| REMOTE_FASTAPI_VERIFIED | NOT_VERIFIED |
| REMOTE_PROXY_VERIFIED | NOT_VERIFIED |
| REMOTE_BUSINESS_E2E_VERIFIED | NOT_VERIFIED |
| SERVER_STAGING_E2E_VERIFIED | NOT_VERIFIED |

## 第二阶段已开始的本地工作

新system_engine_policy.py是纯基线策略模块，没有SSH/Docker/文件删除操作。它按实际Engine身份和资源ID保留已有对象，仅在现有资源被明确列入保护集时接受其基线；未知对象、namespace/Volume冲突、部分清单、Engine漂移、原对象变化或未批准的新对象均拒绝。后续由驱动先校验本轮对象的镜像/标签/限制/cgroup，再传入这些已验证ID进行比较；策略本身始终deploymentAuthorized=false、cleanupAllowed=false。

8项本地测试通过，含无关容器保留、未知baota网络阻断、显式保护后不变、归属/计数缺失与变更拒绝；Ruff通过。日志artifacts/staging-deploy-v3/system-engine-policy-tests.log。该局部模块不等于完整部署驱动、本地真实Docker复验或远端部署通过。

API镜像及三归档仍冻结。Docker26的实际导入ID须以config digest/rootfs/平台与Source验证建立映射，不能把DockerDesktop下的manifest ID直接当作已在此Engine导入的ID；不因此重建或更换产品镜像。
