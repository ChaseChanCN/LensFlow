# M2-R1 L3-02 写入前比较停止

原计划SHA `7e5d13b7668039d024d57a2882379e8b4c612067d7232eae25b2c15e686701f5`，批准引用call_ee11c7192e4446389c17f9e6559d64ee。

第1连接完整上传并校验3份归档，原Compose不变；可用RAM14,022,696,960字节、磁盘46,521,044,992字节。第2连接再次通过基础准入，但完整元数据直接比较返回 `CONTAINER_METADATA_CHANGED_SINCE_UPLOAD`。实际阶段PREWRITE，apiStopped/migrationAttempted/adminCreated/revocationWritten/apiReplaced均false；未导入镜像、未解包、未启动迁移。两次连接已关闭，不重连。

原程序比较了包含Mounts/网络别名列表的完整JSON，没有规范化集合顺序，也没有输出差异字段。因此本轮不能证明实际安全配置变更；顺序差异是本地发现的可能原因，尚待一次新批准连接核对。

源文件在修改前全部校验原plan绑定并保存到 `m2-r1-evidence/L3-02/frozen-source/`，common+execute组合SHA与连接记账一致。`upload-result.json`、`execute-result.json`、`STOPPED.json` 均保留。新程序仅排序Mounts和网络Aliases/DNSNames，保留所有字段/重复项；元数据变化会输出字段名，真实值变化继续阻断。

本地25项测试覆盖既有16项传输/安全解包/DPAPI/HTTP禁止重定向，以及集合顺序等价、不可隐藏ID/owner/project/image/limits/ports/卷/Endpoint变化、私密凭据重用不重生成。测试不是远端通过证据。已完成的真实PG28项、后端825通过和镜像身份不变。

若批准L3-03，只需一个新执行连接，复用已上传的 `-02` 归档；无需重传、重建或再创建新的发布目录。本机DPAPI文件已生成但账号尚未创建，秘密没有写入项目/日志/聊天；后续读取仍在本机当前用户内完成。
