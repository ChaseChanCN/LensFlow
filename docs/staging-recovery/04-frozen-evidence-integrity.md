# 冻结证据完整性

本轮只读取并核对原 `docs/staging/evidence/evidence-sha256.json` 的165条，以及 `freeze-manifest-20261024.json` 的5个引用。后者覆盖旧清单本身、19号事故冻结说明、机器冻结记录和两个源码归档。原清单、日志、失败记录、报告及归档均不重写。

结果见 [frozen-evidence-audit.json](evidence/frozen-evidence-audit.json)：`VERIFIED_FROZEN_EVIDENCE`，历史165项与冻结引用5项均无缺失/哈希变化。哈希匹配证明本地文件与冻结清单一致，不证明原始采集已经包含事故根因，也不证明远端当前健康。

版本对账见 [source-lineage.json](evidence/source-lineage.json)：

- `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`：真实构建、迁移、HTTP/本地TLS历史证据；只适用于重启前。
- `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`：上下文安全补丁，`LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED`，没有借用旧版构建/部署验收。
- 本轮独立S1-R capsule：见 `evidence/s1r-candidate.json`；同样未构建/部署，哈希算法与旧S1明确区分。

工具对历史文件变化、缺失、重复清单、路径穿越、私钥/env路径和符号链接拒绝处理。发现变化必须停止解释后续证据，不自动修复或恢复原文件。输出仅允许新建 `docs/staging-recovery/evidence/*.json`；已有目标拒绝覆盖。新清单不包含自身，记录其他新证据与候选归档哈希。

Git与只读工程使用前后指纹核对；共享common-dir不能当作分支可写授权。原有主项目微信桥接与S1脏改动保持原样，后端业务源码与数据库不修改。
