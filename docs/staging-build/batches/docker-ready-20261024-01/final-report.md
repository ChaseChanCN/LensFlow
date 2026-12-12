# S1-Build Docker Ready — 最终实际交付报告

批次：`docker-ready-20261024-01/run-03`。报告生成：2026-10-24T13:50:59.343737+00:00。

**OCI_DELIVERY_READY / LOCAL_RUNTIME_VERIFIED / VERIFIED_LOCAL_BACKEND_E2E**。

本轮完成了本地 Linux 镜像实际构建与一次 --no-cache 重建比对、归档独立进程复验和真实 PostgreSQL/FastAPI/Nginx 业务验收。没有连接原共享服务器，没有实施部署、DNS、ACME 或客户端修改。所有结论限于该准确源码与本机环境。

## 1. Builder

Windows Docker Desktop Linux Engine，Client/Server29.9.2，Compose5.6.1，Buildx0.38.1，BuildKit0.34.0；8CPU，Engine内存8233025536字节，linux/amd64。CLI为Docker Inc有效签名。显式端点 `npipe:////./pipe/dockerDesktopLinuxEngine`；核验desktop-linux节点/本地Docker driver，无远程Builder、无registry mirror。要求的version/info/context/compose/buildx真实命令和退出码均已保留。

首次镜像拉取后宿主可用内存不足2GiB，run-01在API构建之前安全停止。用户释放内存后实测门槛通过，门槛保持可用磁盘10GiB、可用内存2GiB；没有关闭用户应用或修改Docker资源设置。Docker/BuildKit缓存和镜像保留，不执行prune。`448MiB`仅三个常驻容器上限合计，不是宿主总占用或共享服务器安全证明。

## 2. Source与确定性

旧候选：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`（历史未有Builder批次保留）。

最终新候选：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`，`LENSFLOW_SOURCE_MANIFEST_V2`。Windows和WSL Ubuntu分别验证当前工作树、源码归档和含53wheels上下文。上下文SHA：`73d7c5658c0cd627739efde2169022862c37af566b3b78238889fcd29116d0b7`。53版本及SHA锁定不变；没有升级原49版本，没有关闭TLS或哈希验证。

真实构建使用固定Python3.12-slim-bookworm digest，linux/amd64、RUN network=none、pull=false、SOURCE_DATE_EPOCH=0、OCI exporter rewrite-timestamp=true。第二次相同输入添加--no-cache：config、runtime manifest、index chain、完整OCI归档SHA全部相同。该事实支持同一Builder/导出器上的本轮可重复性，不能据此承诺任意未来BuildKit版本字节相同。

## 3. 镜像身份

API Docker29 Engine Image ID：`sha256:ba51da99f7865ecc7e8197c4858540f4422f814b1a22f6dcaf141f2a1b2b312d`。

API config digest：`sha256:9f46db043d469ce8baa79655f2987473b1793212d24cc166fabe881c35c96c2f`。

API runtime manifest digest：`sha256:ba51da99f7865ecc7e8197c4858540f4422f814b1a22f6dcaf141f2a1b2b312d`。

OCI布局index.json SHA：`sha256:6587b4c73316c8ca8f70cd69116479dad779717a2212d63b692e9606d4fe946b`。

API Python3.12.15、glibc2.36、默认/实际UID10001；FastAPI入口app.main:app，经受控runtime启动单Worker；53锁定依赖版本、pip check、原生扩展导入通过。完整安装列表54项，额外项为base自带pip。镜像/app、/home、/run扩展扫描154个普通文件，未发现真实.env、私钥文件或私钥PEM；层解析器另核验层摘要/路径与敏感文件规则。明确区分这些检查的范围，不声称扫描所有基础证书或宿主文件。

PG固定官方索引/Engine ID：`sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36`。
PG amd64 manifest：`sha256:cbf42f0edc946c0bc1b8eeed62403734e1f25dc67a3491455d07a92fdb558b28`。
PG config：`sha256:6a2e324ebe59af6031c4c1cd96c1d5072c2ebc36563d2196365e43b8297c062d`。

Nginx固定官方索引/Engine ID：`sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951`。
Nginx amd64 manifest：`sha256:84ed8c0dd296c188bfc24ed506f46589e9285fb0b11cf3a04d91d524d3067e11`。
Nginx config：`sha256:88f52f3d58a505b7e1ad96ca6969478517bcccb58418e75a54223271a64da7df`。

官方根索引→amd64清单→config已通过registry原始字节摘要链核验。Docker29 containerd的Engine Id可为索引/清单，不能与config混为一谈。API未push；本地RepoDigests不是registry发布证明。

## 4. 实际归档

| 文件 | 实际格式 | 大小（字节） | SHA256 |
|---|---|---:|---|
| lensflow-api.oci.tar | OCI_IMAGE_LAYOUT_ARCHIVE | 165294080 | `e059d0ed9948b40a3b44a5a3958fce8a76bf16c46519a8a59db2a9ded97f8b57` |
| lensflow-api.docker.tar | DOCKER_IMAGE_ARCHIVE | 165295104 | `d10bba7da6b8fa24b2527c159d1797b43e441d016f05b42a9e95ad02a5c30f10` |
| postgres16.docker.tar | DOCKER_IMAGE_ARCHIVE | 116749312 | `f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3` |
| nginx.docker.tar | DOCKER_IMAGE_ARCHIVE | 26977280 | `634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6` |

位置：`artifacts/staging-build/docker-ready-20261024-01/delivery/`。图片镜像合计474315776字节，另有source/context/config/manifests/README/checksums。所有build/export命令exit0；逐文件独立Python进程读取归档验证，复制后的交付文件再次新进程复验，checksum全部匹配。API主归档为OCI Image Layout；三个.docker.tar是Docker Archive，未伪装为OCI。

## 5. Compose、迁移与HTTP

Compose5.6.1真实parser解析base+low-resource overlay，并经安全策略审核：独占随机namespace/owner，禁止pull/build、外部通道关闭、只读rootfs、非root、cap_drop ALL、no-new-privileges、轮转日志、仅127.0.0.1端口、DB无宿主端口、媒体/缓存/PG独占卷。配置不持久化实际密码/JWT。

PG16.15实际迁移：`c9d1e3f5a767`，32张public基础表。数据库OID16385是本次新库查询结果，与旧远端OID无继承关系。新库名称/owner/marker/OID匹配，应用角色非superuser、非recovery；post-E2E只读事务额外核验。数据为合成3用户、1预约、1订单、1照片、1正式交付。

受控API作业经Nginx真实HTTP：26步业务请求、9步安全smoke、1次额外授权签发，共36次。预约→确认→客户订单→照片→选片→409 CAS冲突→显式读取最新→提交→精修→正式Delivery→MediaGrant→原始JPEG下载均通过。跨客户订单/授权403，无grant/无效grant401，query grant与_wx_redirect422。

正式JPEG：4308字节，SHA256 `c1a76e56fc6f7f8bf7de16e048578d47291f85148775428d2d882b0c1baa0831`，原图640×360；下载字节与合成源及授权hash一致。没有真实短信、微信兑换、收费API或大文件/并发压测。此为真实Docker PG16 HTTP验收，不是SQLite TestClient。

run-03三服务健康，未观察到OOM/自动重启。完成后按精确Container ID核验owner/project/source停止，只保留独占容器/卷及失败证据。最后宿主回环检查状态以 `evidence/run-03-host-loopback-*.json` 为准，业务闭环记录在run-03/local-runtime.json。

## 6. 实际故障与修复

- run-01资源门槛阻断；未降低门槛。基础镜像保留，未在共享服务器回退构建。
- Docker29镜像身份：旧工具把Engine Id误当config；现分别验证Engine descriptor、官方索引链、config、rootfs、runtime manifest，支持OCI嵌套索引/attestation；无缓存重建使用相同OCI exporter。
- run-02实际HTTP在照片201后下一状态PATCH503（约5003ms）。request session在commit/refresh后仍占连接，BackgroundTasks的分析服务另开Session；单槽QueuePool导致争用。将pool1调整为2，overflow0，PG max_connections12，容器上限保持不变。QueuePool自动测试证明一槽不能重叠而两槽可以，配置测试拒绝一槽。无延时重放、无业务接口或状态规则修改。
- 运行工具增加安全的阶段/失败route/status、迁移、健康和精确停止证据；不输出JWT、密码或数据库DSN。

完整失败批次、日志和旧冻结报告保持原处。旧evidence manifest中指向当前工具文件的5条历史hash随本轮授权修复变化，已在historical-preservation.json单独列出；旧文档与归档文件全部保持原字节。

## 7. 回归

最终工具安全回归实际：**511 passed,1 skipped**（原503+1基础上新增8个case）。相关Python文件ruff通过。一次最终验证误指向PG专项测试目录，在导入fixture之前因缺少postgres_sandbox停止，未连接数据库；失败日志保留，随后使用既有unit_tests正确命令重新通过511+1。此前真正run-02业务失败亦保留，不能用最终成功覆盖。

自动测试覆盖Docker29 config/Engine descriptor分离、索引/attestation链和损坏引用、registry篡改、源码/依赖完整性、敏感配置隔离、资源门槛、Compose硬化、请求/后台会话连接池重叠。未重新运行高负载远端PG审计或声称真机微信通过。

## 8. 修改范围

本轮7个实现/测试/配置文件：

- `deploy/staging-v2/compose.staging.yml`
- `scripts/staging_v2/build_release.py`
- `scripts/staging_v2/container_e2e.py`
- `scripts/staging_v2/image_archive.py`
- `scripts/staging_v2/local_runtime.py`
- `scripts/staging_v2/tests/test_build_supply_chain.py`
- `scripts/staging_v2/verify_runtime_config.py`

新增批次文档与证据：`docs/staging-build/batches/docker-ready-20261024-01/`。
新增候选、运行与交付：`artifacts/staging-build/docker-ready-20261024-01/`。

主仓库原有改动保留，无Git提交/推送/分支切换；两个客户端公开文件hash与Git状态均与本轮开始一致。后台业务实现未修改。

## 9. 最终等级与后续条件

已取得：VERIFIED_BUILDER、VERIFIED_IMAGE_BUILD、VERIFIED_IMAGE_CONTENT、VERIFIED_IMAGE_EXPORT、VERIFIED_COMPOSE、VERIFIED_LOCAL_RUNTIME、VERIFIED_LOCAL_BACKEND_E2E。

本地交付：OCI_DELIVERY_READY、LOCAL_RUNTIME_VERIFIED。旧BUILD_BLOCKED_NO_EXECUTABLE_BUILDER属于历史批次，未抹除。

仍待验：全新Engine离线导入和名称/digest恢复、另一Engine版本/架构、真实HTTPS、真实微信与iOS/Android/HarmonyOS跨端设备。Docker Archive的RepoTags为空，不能假定导入后一定还原官方digest引用；任何目标Engine必须先离线验证引用与源码/config/rootfs再获准运行。完整说明见交付README。

服务器部署尚未授权/执行。未来部署前需重新核实回滚后主机身份、网站/MySQL/邮件健康、峰值资源与独立部署位置、准确owner/namespace、导入兼容与回滚计划，以及新的部署级授权。域名与ACME、真实AppID/合法域名/隐私/权限等另行验收。本地448MiB容器上限和HTTP成功均不能代替共享主机容量评估。

完成后停止，不自动部署。
