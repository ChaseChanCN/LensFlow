# M2-R1 L3-01 上传失败与本地修复记录

本轮写入批准引用 call_f39fb9d5efb84b03a556ae7d34340115，计划SHA `9c52d56f1de81ee7eba27f5af2f53f0b4f4173866eb7e20bc2f6c3c0dbff2ccd`。

2026-11-02 16:28:51北京时间启动第1次SSH，已认证并通过全部写入前门禁。可用RAM14,012,096,512字节、磁盘46,521,180,160字节。随后创建独立 `.../m2-r1-454afae5932b-01` 目录及私密预检回执，上传长度头解析ValueError后连接关闭。没有执行第二阶段；镜像导入、API停止、数据库迁移、管理员创建均为未执行。

错误由本轮上传程序引入：通用subprocess封装未关闭stdin，固定只读 `docker exec -i psql -c ...` 也继承传输流，消耗上传协议数据。运行回执不包含原始头字节，因此不能恢复其具体内容；上述原因由代码及真实本地子进程测试支持。已移除SQL的 `-i`，默认所有不需要输入的子进程使用DEVNULL，并在远端门禁通过后握手才发送归档。

证据位于 `m2-r1-evidence/L3-01/`：

- `upload-connection-start.json`、`upload-result.json`：1次连接、退出2、ALL_PREWRITE_GATES_PASSED→UPLOAD_STOPPED，BrokenPipeError；未自动重试。
- `attempt01-common.py`、`attempt01-upload.py`、`attempt01-launch.py`：失败程序原样保留；组合源码SHA与连接记账匹配。
- `STOPPED.json`：执行连接未使用，不挪作重试；旧预算不复用。
- `local-transport-tests.log`：首轮11通过/1失败（Windows绝对路径判定），保留失败；修正跨平台路径检查后通过。
- `local-transport-tests-02.log`：12通过；`local-transport-tests-final.log`：14通过；补验DPAPI私密文件/PowerShell兼容及禁止认证重定向后，`local-transport-tests-sealed.log` 最终16通过。
- `ops-ruff-sealed.log`：最终Ruff通过。测试实际执行了Windows子进程stdin隔离、文件接收/回读、截断/校验失败、安全解包、DPAPI当前用户加解密和迁移指令编译；没有把它们当作修复后的真实SSH上传成功。

原有API仍为旧Source/revision，当前无证据表明任何业务服务被停止。失败目录保留，其完整当前目录清单未额外远程读取。后续需新的L3-02批准，使用新 `-02` 目录和独立恢复库；原封存镜像与两个发布归档保持不变。
