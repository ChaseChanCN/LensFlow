# H02停止后的Docker状态只读核查范围

2026-11-01。状态 **PREPARED_NOT_AUTHORIZED**。本次是单独的一次只读核查申请，不是第三次部署，不延长或重用H01/H02批准。

## 原因与已知限制

H02在2026-10-31 13:33:04 UTC发起唯一部署连接，主机指纹及认证通过，7.234秒后以GUARD_FOREIGN_DOCKER_UNIT停止，ownRootCreated=false。该代码说明至少一个Docker相关unit未报告精确not-found/inactive/dead；可能是安装但未运行、masked、运行中或其他状态，具体unit及状态没有保留。不能据此断言有运行中的Docker，也不能继续假定原来没有Docker的历史观察仍有效。

H02部署预算已使用，观察连接只允许在部署成功后使用，因此不具备执行条件。当前没有任何LensFlow远端目录、镜像、PG或容器部署成功的证据；没有自动重试。原计划、批准、过期及续期记录、start/result均完整保留。

此次取得明确元数据后，再依据事实决定部署兼容方案；不在本次核查内修改或放宽部署条件。

## 固定身份和连接预算

| 项目 | 唯一范围 |
|---|---|
| 目标 | root@8.138.5.87:22 |
| ED25519 | SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw，严格known_hosts |
| 身份 | 主机名iZ7xvc6kgcbss4vkj304raZ、root UID、x86_64；不符则停止 |
| 连接 | 至多1次新SSH、1次本机无回显密码输入、1个固定远端程序，不自动重连 |
| 时间 | 客户端总计最多120秒（含认证），远端程序最多60秒；明确批准后签发最长4小时绝对UTC窗口 |
| 转发 | 无-L/-R、无端口开放或隧道，无agent转发 |
| 本机入口 | scripts/staging_deploy_v3/run-approved-docker-inventory.cmd |
| 本机证据 | docs/staging-deploy-v3/evidence/docker-inventory-01，create-only计划/start/result |

本机prepare只读取既有公有known_hosts记录并计算SHA，不连接服务器。最终计划绑定本文、远端程序/模块、本机wrapper、入口、Python/OpenSSH可执行文件、公有pin/trust、参数helper及本地校验import依赖（common.py、包初始化文件和helper导入的模块）。这些绑定文件改变即拒绝。明确答复后才写新grant及答复引用，预算在尝试SSH之前记账；过期等本地拒绝不会误记为SSH已使用。

密码仅由Windows原生OpenSSH在本机窗口交互读取；不发聊天、不由Python读取或记录。鉴于此前电脑控制策略限制，使用用户已成功操作的手动CMD入口。

## 唯一允许的远端读取

1. 身份：UTC时间、主机名、UID/GID、架构和boot ID。身份不匹配时不继续枚举。
2. systemd：仅docker.service、docker.socket、containerd.service，各最多一次固定systemctl show。仅查询Id、LoadState、ActiveState、SubState、NRestarts、MainPID、FragmentPath、UnitFileState、Names、ControlGroup。明确记录缺省属性，不将不存在的counter补为0；已安装、masked、active等状态作为数据保留，不触发部署或修复。
3. 进程：有界扫描/proc，仅对comm恰为dockerd/containerd的进程保留PID、comm、可执行文件路径、/proc/PID目录的UID/GID所有权元数据及cgroup中的unit/slice归属；UID/GID不冒充另行查询的进程real/effective credentials。仅为识别这些进程读取必要的comm、exe、cgroup/stat元数据；不读取cmdline、environ或其他进程业务细节，不输出命令参数和环境变量。
4. socket：仅对以下六个固定路径做lstat文件元数据读取，保留存在/缺失/不可读、类型、symlink、UID/GID、权限和inode/device；不跟随叶子symlink读取内容、不打开或连接任何socket。

```
/run/docker.sock
/var/run/docker.sock
/run/containerd/containerd.sock
/var/run/containerd/containerd.sock
/opt/lensflow-staging-v3/engine/docker.sock
/opt/lensflow-staging-s1-20261024/docker.sock
```

每个组件独立记录成功/缺失/固定错误码；遇问题保留已取得的组件元数据，不将部分结果伪造为完整健康。只持久化固定字段投影，原始systemctl stdout/stderr和异常细节不保存；输出、单命令、进程扫描及总时间均有上限。

单次systemctl查询最多3秒，stdout+stderr合计最多32768字节；进程扫描最多4秒、最多16个目标daemon记录；远端总输出最多65536字节，本机stdout最多131072、stderr最多65536字节。超时仅回收本程序Popen创建的systemctl子进程组，不按发现的daemon PID执行kill或服务控制。

## 排除事项

不运行docker/containerd客户端、不inspect容器/卷、不访问daemon API，不读取unit文件内容、daemon配置、私钥、账号凭据、环境文件或业务数据；不连接MySQL/PG，不运行SQL、不做网站/TLS/邮件/短信/其他项目HTTP探测。

不创建远端目录或写脚本文件；固定已封存程序通过SSH命令以内存方式执行，无发布包上传/落盘。不安装/卸载/启动/停止/disable任何服务或容器，不daemon-reload，不修改防火墙、转发、路由、原网站/邮件、其他项目、CDN/DNS、安全组或云资源。不接管已有Docker、不删除任何数据。

所有结果仅用于判断下一步。若需要适配已安装unit、利用现有Engine或调整任何准入条件，先形成具体方案并另行批准，不能由本只读核查授权推导出部署写入权限。

## 验收及批准的含义

本次成功指固定主机已认证、预算内取得可校验的元数据。它不等同服务健康、原项目无影响、Docker可复用或LensFlow部署成功。组件错误、未完成、超时和身份不符均如实记录；失败也不自动重试。

明确批准本文及最终plan SHA后，才创建新grant。当前无grant、无新SSH连接，H01/H02和历史只读预算均不复用。
