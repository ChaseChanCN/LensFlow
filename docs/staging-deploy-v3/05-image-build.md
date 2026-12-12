# 05 — 最新Linux后端镜像构建

最新批次 **`v3-20261031-003440-pool-fix`**；Source SHA256：

```text
0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6
```

API Engine image ID / OCI manifest：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。

结果：VERIFIED_IMAGE_EXPORT。没有沿用旧ba51镜像、318960源码或297cb候选。

| 身份 | 值 |
|---|---|
| OCI config | `sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840` |
| OCI index | `sha256:860be6e6d0c014c090cedea81e06b03c7df1a5fa3091579107e161052535a466` |
| 平台 | linux/amd64 |
| Dockerfile SHA | `b26b3d06fa44369b2b77f5610f885c289832ed6569c403be7ebd27cf5101ff4f` |
| requirements.lock SHA | `a377220bb9bd969f36ee1008525831e0bd0b780027de674303f5fae911a700bb` |
| context SHA | `3f37a3577b4ff1b6b56ee9b610982837883767c7cd614667de6e83ada0686d6f` |
| context bytes | 117,925,850 |

本机containerd存储报告Engine ID为OCI manifest摘要；config、manifest、index不能互换。registryPublication=NOT_PUSHED_LOCAL_ONLY，未推送远程registry。

使用已有Docker Desktop Linux Engine29.9.2、x86_64、8CPU、约7.67GiB Engine内存；这些是本机构建环境，不是ECS规格。未在ECS编译或pip install。

## 供应链

继续使用49个冻结wheel+4个补充wheel，共53个，目标CPython3.12/linux-amd64/manylinux glibc≤2.36；版本未静默升级。

- Python固定：python:3.12-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70。
- PG固定：postgres:16-alpine@sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36。
- Nginx固定：nginx:stable-alpine@sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951。

复用scripts/staging_v2/build_release.py与deploy/staging-v2/build/Dockerfile，pip使用离线wheelhouse、no-index、require-hashes、only-binary，RUN网络关闭。context预先生成并核验；仅复制受控backend、staging_v2及manifest，不纳入.env/数据库/照片/运行Secrets。

## 镜像内部实测

contentProbe=VERIFIED_IMAGE_CONTENT：容器内probe_image调用runtime.verify_source，比较嵌入manifest与实际source roots；实际Python3.12.15、glibc2.36、UID10001非root；53发行版逐一符合Linux lock，pip check退出0，FastAPI/uvicorn/psycopg2/NumPy/OpenCV及Linux依赖导入通过。

probe容器无网络、只读根、资源受限，不连接数据库；自动清理只针对准确创建的probe容器。

build result.runtime=NOT_VERIFIED是构建阶段自身边界，不能凭此宣布PG/API/Nginx业务通过。后续新批次真实PG容器业务已通过，见07，不回写或伪造原build result字段。

旧v3-20261030-200919 / 297cb构建导出成功，但其三次本地运行未通过完整业务；当前必须使用本页新SourceSHA/image ID。

证据：artifacts/staging-build/v3-20261031-003440-pool-fix/build/result.json、api-build.log、commands.json；artifacts/staging-deploy-v3/build-session-pool-fix.json与build-pool-fix-console.log；evidence/dependency-lock-verification.json。
