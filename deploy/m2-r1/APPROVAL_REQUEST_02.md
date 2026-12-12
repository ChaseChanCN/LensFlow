# M2-R1 L3-02：传输修复后的全新精确升级申请

状态：PREPARED_NOT_AUTHORIZED。管理员账号方案不变；L3-01失败后的新连接与新目录需要本次单独批准。

## 已发生的事实

- L3-01第1次连接已认证，主机指纹、Engine、原Compose、3容器/owner/资源限制、原服务unit与监听、loopback及lensflow.icu健康/匿名鉴权门禁全部通过。
- 可用RAM 14,012,096,512字节、磁盘46,521,180,160字节，为单次快照，不是长期容量结论。
- 发布目录 `/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-01` 及私密预检回执已创建，归档接收未完成。没有执行镜像导入、API停止、迁移、建号或proxy reload。
- 我编写的上传程序让只读子进程继承了传输stdin，导致后续长度头解析ValueError；连接关闭，发送线程BrokenPipe。失败程序与回执已保存，未用第二连接继续或重试。该诊断由实际故障位置及本地子进程复现支持，没有额外远端诊断连接。
- 修复为默认子进程DEVNULL、SQL无stdin、门禁通过握手后才发送、严格长度头、单次字节/SHA校验、异常关闭输入及远端/本地双重时限。16项实际本地测试和Ruff通过；不称为真实SSH传输或远端升级通过。

## 本次沿用的范围

沿用 `APPROVAL_REQUEST.md` 第1、2、5、6、7、8节的固定身份、镜像、资源与原服务保护、备份恢复、管理员、迁移、仅API替换、有限认证验收、止损和禁止项。此文件在下列差异处优先；没有授权扩大到其他项目或Provider。

- 目标 `root@8.138.5.87:22`；ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。
- Engine `12711407-d20e-43a0-817e-81d4f2a255e7`，`/run/docker.sock`。
- Project `lensflow_s1_de6826c95049bd23`，原Compose SHA `73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f`，3个旧容器ID仍须与已封存预检相符。
- Source `454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33`。
- 新API config digest `sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2`；API归档SHA `4b1c6e9dc0831ba5b1f5e321ea4005daf72b390583f82ddc9305a06e6d9574e2`。
- 原API发布包SHA `9faa677bd14ee73dccfedf9a83945c5032a11027480c9f0e8145254d9d708523`；原建号附件SHA `5067ae96b66ddcdf6edf13630226987c3dd3b97b964c17130c2edefc4dcbb1d8`。镜像、依赖和归档均未重建或覆盖。

## 唯一差异和新预算

1. **新目录**为 `/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02`；必须不存在。保留失败的 `-01` 目录，不清理、不覆盖、不复用。
2. **新恢复库**为 `lf_m2r1_restore_454afae5932b_02`；必须不存在。只在此副本恢复备份并验证，随后关闭新连接并私密保留；不drop，不覆盖活库。
3. **本机凭据文件**为 `%LOCALAPPDATA%\LensFlow\M2-R1\L3-02\admin-credential.dpapi`，当前用户DPAPI加密，并限制目录ACL。只新增 `staging-admin@lensflow.icu`，不修改已有账号或身份。查看入口 `scripts/show-m2-r1-admin.cmd` 仅供用户在本机原生窗口主动运行，不把密码写入聊天、Git、日志或命令行参数；不用SSH密码作为管理员密码。
4. **最多2次新的SSH连接**：上传900秒，成功后执行1800秒；各最多1次认证。新批准起最长4小时，重新记录绝对UTC授权窗口，不复用L3-01预算。可用已提供的凭据自行认证；不自动重连。任何失败停止；第2次连接只在全部上传SHA验证成功后允许启动，不能挪作上传重试。
5. **上传3份精确归档**：不变的API发布包、不变的建号附件、增加本次 `m2-r1-L3-02-scope.tar`（本申请及本地测试/失败回执；SHA在change-plan-02.json绑定）。新补充归档不含凭据、私有PG备份或客户行。
6. **执行程序明确封存**：`scripts/m2_r1_ops/common.py`、`upload.py`、`execute.py`、`launch.py`、`private_credential.py`，由change-plan-02.json逐文件绑定。传输程序采用stdlib zlib/base64压缩嵌入命令，保留源码哈希，避免Windows命令长度上限；无新依赖、无远端下载/安装。
7. **迁移/建号/验收操作不变**：先停止本项目api冻结写入，再私密备份/独立恢复比对；应用角色执行d0→e1，新增1个管理员，仅替换api；仅本项目proxy一次nginx测试及reload。login一次、me在loopback和本域HTTPS核对同一管理员，logout一次、旧Token两入口均401。观察至少60秒。SMS/WeChat保持关闭，JWT/身份Pepper及原Compose/.env不变，不部署前端。
8. **原服务保护与止损不变**：不改其他项目、宿主MySQL/邮件/Nginx、Docker服务、CDN/DNS/安全组。不删除卷/未知资源，不自动降级或恢复快照覆盖活库。迁移前失败且d0未变可重启旧api；迁移/建号后保留e1与备份，必要时只停止新api，不能让已注销JWT复活。

## 实际验证与未验证

- 原M2候选完整回归825通过/159跳过；真实PG演练28项；镜像smoke7项；管理员专项与注册权限18项。
- 修复后传输/解包/DPAPI/迁移指令本地16项通过；这些不是远端部署或官方平台验收。失败及修正日志都保留。
- 新API Source仍与封存镜像一致。真实SMS、微信官方code交换、Harmony设备、Web真实浏览器仍NOT_VERIFIED。
- 本申请批准后，同一窗口自主完成批准范围，不逐步重复请求密码或许可。资源/身份变化、未知归属、校验失败或连接预算耗尽均停止并报告。
