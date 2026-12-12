# S1-RD — V2确定性规范

生成于 2026-10-24T10:00:32.204651+00:00。

UTF-8 NFC相对POSIX路径；unsigned UTF-8字节升序；逐文件path/bytes/SHA256。整体摘要=不含sourceSHA256字段的紧凑canonical JSON(sort_keys, ensure_ascii=False, separators逗号冒号)+LF的SHA256。拒绝重复/大小写冲突/链接/穿越/私密路径；附加PEM与JWT形态内容拦截，不能保证检测任意硬编码凭据。生成清单自身不纳入源码，嵌入归档；mtime/uid/gid固定为0，gzip mtime0，无主机绝对路径。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
