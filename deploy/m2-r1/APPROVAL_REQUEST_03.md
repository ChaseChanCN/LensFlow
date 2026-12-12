# M2-R1 L3-03：复用已校验归档的单连接执行申请

状态：PREPARED_NOT_AUTHORIZED。L3-02两次连接均已关闭，原预算不复用。

## 已知事实与未确认项

L3-02第1连接完成全部门禁和3份归档上传，远端SHA全部通过；第2连接再次通过旧容器/Engine/服务/资源/DB/HTTPS门禁，但在完整容器元数据与上传时快照直接比较处停止。程序尚未解包、导入镜像、停止api、迁移或建号。回执未输出具体差异字段，因此不能声称服务器配置真的改变，也不能把“数组顺序”写成已远端确认的唯一原因。

Docker元数据中的Mounts及网络Aliases/DNSNames是顺序可变的集合。新比较保留每一个字段和值、保留重复项，仅排序这些集合；容器ID、image、owner、limits、ports、挂载内容、网络Endpoint/IP等任何实际差异仍阻断。先输出原始差异字段名与排序后的差异字段名；仅后者为空且所有既有准入通过时才进入写操作。25项本地测试和Ruff通过，不当作远端执行通过。

## 目标和发布身份保持不变

- `root@8.138.5.87:22`，ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，Engine `12711407-d20e-43a0-817e-81d4f2a255e7`、Socket `/run/docker.sock`。
- Project `lensflow_s1_de6826c95049bd23`；原Compose SHA `73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f`；旧3容器ID、旧API Source、d0 revision仍须匹配。
- 新Source `454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33`；API config digest `sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2`，按原release.json完整核验rootfs/source/config身份。
- 复用已完整上传的 `/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02`，不重新上传或构建；3归档SHA保持L3-02原值（API发布包9faa677b…、建号附件5067ae96…、scope附件6606d073…）。目录必须root私有、文件为root常规文件，内容必须恰为原预检快照+3份归档，任何多余/部分解包/未知内容停止，不覆盖。
- 原 `-01` 失败目录保留，不读取/清理。`-02`只在全部门禁通过后新增解包文件、私有备份和操作回执。

## 本次精确权限

最多 **1次新的SSH连接、1次认证、1800秒**；新批准起最长4小时，绝对UTC窗口另记；无重连、不复用L3-01/02预算。可用用户已提供凭据自行认证，不再要求手动输入。执行代码由change-plan-03.json逐文件/组合源码SHA封存，压缩内联通过SSH执行，不安装依赖。

1. 仅查询既有批准的主机/Engine/3容器/卷/网络/端口/原unit/资源、原Compose SHA和固定PG只读摘要。读取本项目 `-02` 的原元数据快照作规范化比较，输出仅变化字段名，禁止Config.Env/密码/日志/客户行输出。
2. 校验3归档和全部写入前门禁。若有任何规范化后的真实变化，立即关闭连接，保持业务不变，提交字段清单，不能自行接受新值。
3. 通过后沿用L3-02批准的完整步骤和限制：解包已校验发布包及建号附件，仅load新API；停止本项目api，私有pg_dump及新恢复库 `lf_m2r1_restore_454afae5932b_02` 实际restore比对；同名非超级用户应用角色Alembic d0→e1；创建唯一管理员 `staging-admin@lensflow.icu`，不修改/提权现有账号；仅替换api。
4. 原Project/Compose/.env/JWT/身份Pepper/PG/proxy镜像和全部卷保留。只允许本项目proxy一次nginx测试和reload；不重启宿主Nginx或任何其他项目。
5. 新管理员login一次，loopback及本域HTTPS me核对同一身份，logout一次，旧Token两入口均401；有限health及60秒资源/原服务观察。SMS/WeChat、普通密码兼容、旧合成登录保持关闭。没有真实Provider调用、客户业务夹具或前端部署。
6. 复用本机已创建且未投入账号使用的 `%LOCALAPPDATA%\LensFlow\M2-R1\L3-02\admin-credential.dpapi`；不改密码、不重生成、不输出明文。其密文字节SHA纳入本计划，连接开始前本地验证可解密和固定邮箱/强密码格式，失败不消耗SSH。使用既有本机查看入口交付。
7. 失败沿用原止损：迁移前且d0未变时可仅恢复旧api；迁移/建号后保留e1和备份，必要时只停止新api。禁止自动降级、删除/回填撤销、覆盖活库、删除未知资源。恢复副本核对后关闭新连接并保留，不drop，不用于功能测试。

本次原服务/磁盘/RAM门禁、维护上限20分钟、资源/日志上限及保护列表均沿用 `APPROVAL_REQUEST.md` 和 `APPROVAL_REQUEST_02.md`；本文件只将连接缩为一个并复用已校验文件，增加稳定元数据比较和安全本地凭据预检，不扩大其他项目或Provider权限。批准后自主完成整个范围，不逐步再次询问。
