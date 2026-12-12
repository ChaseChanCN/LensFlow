# S1-Deploy-V2 — 镜像引用与内容身份

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

PostgreSQL/Nginx原归档RepoTags为空，实际新Engine导入后RepoTags/RepoDigests仍为空，不能声称官方RepoDigest恢复。先核验固定archive SHA、官方index→amd64 manifest→config、RootFS DiffIDs及导入后重导出的config，再建立带config摘要的受控定位别名。

实际Compose使用已核验的不可变Image ID；标签仅定位。三个镜像映射详见image-mapping-01.json。API Engine ID/runtime manifest为ba51da99…，config为9f46db04…；Source、Engine、config、manifest/index与归档SHA严格区分，未push。

原base/low-resource模板字节保持，新增deploy/staging-deploy-v2/offline-images.yml仅替换镜像引用。Compose5.6.1真实config及create --no-build --pull never成功，镜像引用、资源、安全策略均审核。
