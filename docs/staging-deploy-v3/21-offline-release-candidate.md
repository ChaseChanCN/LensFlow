# 21 — 无秘密离线候选包

状态：`VERIFIED_OFFLINE_RELEASE_CANDIDATE_ONLY`。只在本机新建候选文件；远端上传 **0 bytes**，没有连接服务器、启动daemon、导入镜像、写数据库或取得H部署批准。

## 实际输出

目录：`artifacts/staging-deploy-v3/release-candidate-01/`。

| 项目 | 实测值 |
|---|---|
| 固定最新Source SHA256 | `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6` |
| 归档文件 | `lensflow-staging-v3-candidate.tar` |
| 普通文件成员 | 18（15个显式白名单payload，3个生成的控制文件） |
| Payload总bytes（不含tar头/填充） | 428,151,968 |
| 实际tar bytes | **428,165,120** |
| 实际tar SHA256 | **`1f32d4eabc1fc2bf3a99e11b2c64d384d620f4ce99f2e9082ab0a64f22d3dbc6`** |
| 整个候选目录bytes（含外置控制文件） | 428,178,348 |

外置控制文件：`MANIFEST.json`、`README.md`、`CHECKSUMS.sha256`、`bundle-identity.json`。不包含任何真实密码、JWT、resolved .env、runtime-private、数据库、主演示或客户媒体。

## 包内内容与来源

- 本轮最新build result绑定的三份Docker Archive：LensFlow API、PostgreSQL16、Nginx。重新读取真实归档，核验config/rootfs diffID链、归档SHA/bytes、linux/amd64及API Source标签；不把旧镜像或旧Source冒称最新。
- Docker官方静态`docker-29.9.2.tgz`：86,374,273bytes，SHA `9ac225999fd5e863f7694c728ef23d480616b1e5639328fa309befd4243d69eb`。复核TGZ中8个普通二进制成员、实际解包文件的SHA/bytes、ELF64小端x86_64与既有ELF证明。包中只包含TGZ，不重复塞入235,663,756bytes解包副本。
- 独立Compose插件：32,676,477bytes，SHA `47737f4236e6d3ccea7291995203f8f018058783b4c3a9469119811a0b5db8c0`；来自已有Docker Desktop CLI ISO，来源与ISO摘要单独记录，不声称属于上述官方TGZ。
- 原始V3 Compose候选、原init-db/Nginx配置、作为来源证据的Dockerfile及requirements.lock，保留相对目录结构。
- 最新build result、V2 source manifest、Docker下载/ELF检查及Compose ISO来源的公开证明。

生成器：`scripts/staging_deploy_v3/release_bundle.py`。使用严格显式allowlist，拒绝未知源路径、链接/junction、路径逃逸、秘密/数据库/媒体路径；只写create-only新目录，普通USTAR文件，不提取或执行包内内容。打包前、中、后及外层tar读回均核SHA，当前产品源码manifest保持冻结。

## 验证记录

- 20项小临时fixture自动化测试通过；没有每例复制大镜像。覆盖create-only、未知/秘密/逃逸路径、输入变化、文本密钥/JWT拒绝、文件系统链接元数据、tar符号/硬链接/设备/目录、重复/缺失/未知/篡改成员，以及生成控制文件名称冲突。
- 新增生成器/测试Ruff通过。日志：`artifacts/staging-deploy-v3/release-bundle-tests-final.log`、`release-bundle-ruff-final.log`。
- 真实打包仅执行一次成功，完整日志：`release-bundle-build-01.log`。
- 另起独立Python进程，不使用host binary/image cache重新核验18成员及外置manifest/归档摘要；证据：`docs/staging-deploy-v3/evidence/release-candidate-01-independent.json`。该复验为读取，不是独立Docker Engine导入。

## 明确未完成的部署事项

候选Compose保留环境变量占位，**不表示可以直接在远端启动**。服务器load后必须重新核验config、manifest、平台和真正launch reference；本机OCI manifest/index handle不能当成预知的远端config ID。

官方TGZ与Compose插件的本地静态检查不能证明目标内核、cgroup、seccomp、overlayfs、网络或运行兼容。未单独验证Docker TGZ的publisher signature。

`lensflow.icu`和CDN HTTPS是用户确认的上下文，本包不修改DNS、CDN或TLS。LensFlow无MySQL依赖，不创建共享MySQL账号；不改原网站、Nginx、MySQL、Postfix、Dovecot、其他项目或任何远端内容。

下一次远端部署仍需先解决原服务健康与准确独立daemon/磁盘预算，再取得H精确范围批准；候选包不是批准记录，也不是部署结果。
