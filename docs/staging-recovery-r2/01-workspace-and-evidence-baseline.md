# R2 工作区与继承证据基线

唯一写入主项目 `C:\Users\Chase\Desktop\LensFlow`；微信与鸿蒙只读。主项目branch为design-system，HEAD为02eeb17bf3e7c35be9486bf84e0d854098450e81。微信branch为dev/wechat，与主项目共享Git common-dir；鸿蒙为独立.git、codex/h0-h1分支、HEAD未建立。精确状态及全部既有脏改动见workspace-before.json，不按干净仓库处理。

继承审计重新核验S1历史165项、冻结引用5项、S1-R封存89项，全部匹配。S1/S1-R文档共34份存在，候选A/B/C与冻结清单对应。本轮只新增 `scripts/staging_recovery/r2/` 和 `docs/staging-recovery-r2/`，不改既有工具、候选、后端、迁移、Compose或客户端。

R2不是重新发布源码，三个历史source SHA不变。新工具采用单独文件哈希清单，不把工具新增当作已部署候选版本。工作区前后指纹、protected-roots、changed-files与最终清单共同证明范围；不存在reset/clean/checkout/rebase/commit/push。

证据：[继承审计](evidence/inherited-evidence-audit.json)、[前快照](evidence/workspace-before.json)、[后快照](evidence/workspace-after.json)、[保护结果](evidence/protected-roots.json)。如果任一旧文件变化立即阻断，不自动修复或重新生成旧清单。
