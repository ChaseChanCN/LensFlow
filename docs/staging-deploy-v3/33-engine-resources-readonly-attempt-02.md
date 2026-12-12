# System Engine资源清单：第二次单独授权的只读连接

2026-11-01。PREPARED_NOT_AUTHORIZED。第一次资源调查连接在主机指纹通过后认证失败（9.406秒、exit255、authenticated=false），未执行远端程序、未调用Engine API；原预算已使用并完整保留。本次申请额外一次连接，不复用旧grant/start/result。程序内容及操作范围不变，仅使用新的本机入口、wrapper、输出目录与审批引用。此申请仅完成续接任务第一阶段，不授予Level 3部署写入权限，不复用已消耗的H01/H02或unit核查授权。

## 身份、预算与入口

- 固定root@8.138.5.87:22，ED25519指纹SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw；严格known_hosts、禁用私钥/证书/agent认证、禁用转发。
- 一次新SSH、一次本机无回显密码输入、一个固定Python只读程序；客户端最多120秒、远端最多60秒。新明确批准后签发最长4小时绝对UTC窗口，不自动续期或重连。
- 本机入口scripts/staging_deploy_v3/run-approved-engine-resources-02.cmd；证据目录docs/staging-deploy-v3/evidence/engine-resources-02。prepare只读取本机公有信任记录、计算SHA，不连接ECS。
- 计划绑定本文、程序及模块、wrapper、入口、Python/OpenSSH、本机校验依赖和公有pin/trust；改变即拒绝。grant及当前答复引用在批准后才写入。start记账在尝试SSH前创建，本地过期拒绝不消耗连接名额。

## 固定只读操作

1. 验证主机名iZ7xvc6kgcbss4vkj304raZ、UID0及x86_64；lstat固定/run/docker.sock，必须是root所有的socket、非叶子symlink。身份或socket异常即保留固定错误，不尝试其他socket。
2. 仅连接/run/docker.sock，通过标准HTTP库发送最多5次白名单GET：/version；按其ApiVersion校验并添加版本前缀后的/info、/containers/json?all=1、/networks、/volumes。每次连接/读取最多3秒、响应最多1048576字节；不重试，不重定向，不使用代理或Docker客户端配置。
3. /version仅保留Version、ApiVersion、MinAPIVersion、Os、Arch；/info仅保留ID、ServerVersion、DockerRootDir、Driver、CgroupDriver、OSType、Architecture、Containers、ContainersRunning、ContainersStopped、Images、NCPU、MemTotal及缺省字段。
4. 容器只保留ID、名称、状态、ImageID及两个归属标签；网络只保留ID、名称、driver、IPAM子网及归属标签；Volume只保留名称、driver及归属标签。归属标签严格限制为com.docker.compose.project与lensflow.s1.owner，不导出其他标签。
5. 精确记录清单原始数量；每类最多投影128条。超限明确truncated，不将其当作完整清单；查询失败、权限不足、未知格式和缺失字段保留NOT_VERIFIED/null count，不能转为零。Docker明确返回Volumes:null可按API约定解释为空Volume列表，但缺少Volumes字段不可这样解释。
6. 只对后续候选namespace **lensflow_s1_0c7fcf11b75cf206** 作名称前缀及project标签冲突判断；不创建该namespace。只有全部清单完整、数量与Engine容器计数一致才给出明确冲突布尔值，否则保持UNKNOWN。未归属资源单独计数，不赋予写入/清理权限。
7. 为磁盘预算，只对/opt及Engine报告的DockerRootDir做stat/statvfs文件系统元数据读取，不枚举或读取目录内容。分别保留device、availableBytes及8GiB导入规划余量是否满足；同一设备不重复相加空间。三镜像归档已验证合计309030912字节；8GiB为覆盖导入层/缓存/暂存与合理余量的保守规划，不是远端峰值实测。正式部署还须结合实际driver、上传清单和原业务保留空间重新准入。

API资料：[Docker Engine版本化API说明](https://docs.docker.com/reference/api/engine/)。选择实际报告的API版本，不硬编码历史Docker版本。

## 输出与安全边界

仅固定投影可保存，原始API响应、HTTP错误正文、systemd/容器配置、容器Env、Command、日志、卷内容、密码和Token不导出或记录；不调用容器inspect、日志、exec、下载或认证接口。标准列表响应在内存有界解码后立即按字段筛选，额外字段不用于判断、不持久化。

不发送POST/PUT/DELETE等写请求，不安装/重启dockerd，不修改daemon.json或DockerRootDir，不创建/停止/删除Docker对象，不读取数据库或其他项目文件，不清理全局镜像/网络/Volume，不修改网站、MySQL、邮件、SSH、防火墙、CDN/DNS/安全组或云资源。

程序总输出上限65536字节；超限明确输出截断并将完整性与冲突判断恢复为未知，不能声称清单已验证。本机stdout最多131072字节、stderr最多65536字节，仅持久化校验后的结构化结果。

查询失败或资源冲突只形成报告，不自动扩大查询、不删除资源、不开始部署。客户端和远端均不写部署文件，只有封存程序经SSH命令以内存方式执行。

## 验收及后续

本地测试、Source/归档冻结证据另见31。只读连接成功与Engine完整清单验证分别判定；部分结果不能声称Engine为空、可复用或Staging已部署。

实际Engine清单取得后才实施第二阶段适配，允许系统Engine基线运行、区分现有资源与本轮对象、严格限定止损对象；第三阶段本地真实复验完成后，再提出包含当前Engine ID、精确资源和新窗口的Level 3批准。本次批准不转换为这些写入权限。
