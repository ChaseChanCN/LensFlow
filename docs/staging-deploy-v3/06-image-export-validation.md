# 06 — 最新镜像归档与身份校验

最新批次 **`v3-20261031-003440-pool-fix`**；Source SHA256：

```text
0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6
```

API Engine image ID / OCI manifest：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。

本次文档复核实际重新读取四份归档，确认存在、大小和重算SHA均匹配build result。目录artifacts/staging-build/v3-20261031-003440-pool-fix/build/。

| 文件 | 实际bytes | 重算SHA256 |
|---|---:|---|
| lensflow-api.docker.tar | 165,304,320 | `2fadcd45be376460387be9d012877a1697d86759a4d2ff04f9998af7a3acdcf8` |
| nginx.docker.tar | 26,977,280 | `634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6` |
| postgres16.docker.tar | 116,749,312 | `f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3` |
| lensflow-api.oci.tar | 165,303,296 | `36486b05df0ebfd40748a2d98b17d0ce2c25e1fd742c342a97edb24022257b75` |

三份Docker归档合计309,030,912bytes，约294.71MiB；仅为候选归档大小，**实际远端上传为0bytes**，并非已批准的最终传输/磁盘总预算。context不供远端编译。

## 摘要与语义

- OCI index：`sha256:860be6e6d0c014c090cedea81e06b03c7df1a5fa3091579107e161052535a466`。
- OCI manifest / 本机Engine引用：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。
- API config：`sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840`。

Docker与OCI API归档的config/rootfs diffID链一致，封装不同导致归档SHA不同。API配置linux/amd64、USER10001:10001、/app/backend、python -m scripts.staging_v2.runtime serve。PG/Nginx基础config的user=null不等于Compose实际以root运行，07实际UID分别70:70和10001:10001。

## 校验边界

归档验证状态VERIFIED_ARCHIVE_STRUCTURE_AND_CONTENT，核验结构/config/层摘要/source label；同时明确imageSourceFilesVerified=false、runtimeExecuted=false。不能称归档解析器已逐源码文件证明镜像内容或执行过业务。

镜像内逐源码检查另由05的probe_image→runtime.verify_source证明；实际业务另由07真实PG/API/Nginx证明。三类证据分别保留。

本批记录本机Engine载入/内容probe，没有新一轮“另一个全新独立Engine再次离线导入”的记录，不能借用历史S1独立Engine结果。远端重算SHA、load、平台/config/ImageID及Compose引用核验均未执行，远端部署写入尚未批准。

## 独立Engine候选的本地文件检查

新增候选来自Docker官方HTTPS地址https://download.docker.com/linux/static/stable/x86_64/docker-29.9.2.tgz，下载记录为evidence/docker-static-candidate-download.json。此处只做本地文件校验，不是daemon启动或服务器兼容性验收，也没有独立验证publisher signature。

| 项目 | 本地复核结果 |
|---|---|
| 官方TGZ大小 | 86,374,273bytes |
| 官方TGZ重算SHA256 | 9ac225999fd5e863f7694c728ef23d480616b1e5639328fa309befd4243d69eb |
| 8个二进制解包总量 | 235,663,756bytes |
| 架构与链接元数据 | 全部ELF64、小端、machine62/x86_64；PT_INTERP与DT_NEEDED均为空 |
| 归档与文件一致性 | 8个正规文件成员的SHA/bytes与本地白名单解包文件、下载记录全部匹配；无链接成员 |
| 执行与部署 | binaryExecuted=false、daemonStarted=false、remoteUploaded=false |

这份官方TGZ不含Docker Compose插件。现有本地Compose候选为.cache/staging-deploy-v2/engine-binaries-01/docker-compose，32,676,477bytes，重算SHA256=47737f4236e6d3ccea7291995203f8f018058783b4c3a9469119811a0b5db8c0，与历史本机Docker Desktop CLI ISO来源记录一致；它不是该官方TGZ的组成部分。选用前仍需将插件来源、SHA和大小单独列入准确批准清单。

旧ISO提取的dockerd/containerd/runc/docker-proxy存在宿主共享库依赖，不能称整套静态包；它们与这次官方静态候选必须分开。历史WSL clean-import工具固定旧Source318960...与旧归档，且PrivateNetwork/bridge=none仅支持隔离导入，不得改旧常量冒充V3业务验收。旧deploy/staging/bootstrap-isolated-docker.sh绑定旧路径、旧低内存门槛和本机代理，不能直接用于本批。新候选仍未验证宿主内核、cgroup、seccomp、overlayfs、网络和真实运行行为。证据：evidence/docker-static-elf-inspection.json；历史来源见docs/staging-deploy-v2/evidence/local-engine-binary-provenance.json与local-engine-cli-provenance.json。

批准前须解决原业务健康未通过、独立daemon方案与完整磁盘预算。较新有界诊断已观测根文件系统总量84,151,820,288bytes（78.37GiB）、可用47,930,671,104bytes（44.64GiB）；较早7.49GiB已是历史值，不能再当当前剩余空间。resizeCommandsExecuted=false，本轮程序没有扩盘。较新诊断未重查Docker，先前unit/socket不存在的范围仍见02；不能据此默认任意daemon安装或接管。预算须包含归档、二进制、解压层、daemon、PG/媒体/缓存、日志和原业务冗余。任何SHA/source/平台不一致即止损；不隐式pull、不在服务器build、不prune或清理未知资源。

证据：本批build/result.json；docs/staging-build/batches/v3-20261031-003440-pool-fix/evidence/build-*-export.json；磁盘更新见evidence/service-diagnostics-01/diagnostic-result.json。本次文档更新仅本地文件复核，没有连接Docker Engine、服务器或浏览器。远端H部署写入仍未批准。

## 后续本地Linux二进制与Compose解析探针

后续独立探针 `evidence/binary-versions-probe.json` 已核验Compose插件ELF64/x86_64、无PT_INTERP/DT_NEEDED，且SHA/大小匹配上述ISO记录。在已有可信API镜像内，以UID10001、只读根、network=none、cap_drop ALL、128MiB上限执行版本命令，得到Docker CLI29.9.2、dockerd29.9.2、Compose v5.6.1。只执行 `--version`/`version`，没有启动候选daemon或数据库；临时容器自动移除。不能用版本命令证明候选daemon在ECS启动成功。

`evidence/linux-compose-parse.json` 另记录同样隔离条件下的Linux插件实际 `config --format json`：api/db/migrate/proxy四服务、DB_TYPE=postgresql、PG/API不发布端口、唯一代理入口127.0.0.1:47115、所有镜像pull_policy=never。Compose解析所需密码仅在子进程内存生成，没有输出完整resolved config/秘密，没有挂Docker socket，也未启动任何服务。47115只是候选，远端使用前仍需新授权范围内核查冲突。实际远端配置还须核验镜像导入后的身份映射和真实Linuxbind路径。
