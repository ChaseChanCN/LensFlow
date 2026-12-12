# LensFlow S1-Deploy-V3：新H02精确部署审批范围

2026-10-31。本文件是H01初检停止后的**新H02申请**，当前PREPARED_NOT_AUTHORIZED。H01认证成功但GUARD_UNIT_FORMAT停止，ownRootCreated=false，连接已关闭、预算已消耗；未进行发布归档接收或LensFlow部署写入。原08及H01证据保留不变，详见[23](23-h01-attempt-and-unit-parser-fix.md)。本H02尚无grant或连接；须新明确批准，不能复用旧窗口/预算。

## 1. 已确认边界及完成证据

- 用户已确认“按独立 PostgreSQL 继续”，引用 `current-chat:user-reply:call_0a09b47f895f468ab3ea6ff787215616:question0`。不连接/创建共享MySQL账号、不重置密码；成功SQL健康仍为NOT_VERIFIED。
- `lensflow.icu` HTTPS由CDN提供。其他域名属于其他项目，禁止修改其任何内容。本轮不改CDN、DNS、源站Nginx、80/443、安全组、邮件、云资源或生产数据。
- 两次历史只读SSH及一次H01部署初检连接均已关闭；H01部署预算已消费，观察阶段因未部署成功而不具备执行条件。本H02申请额外一次部署连接与一次成功后的观察连接，不复用旧批准。
- 当前产品源码SHA：`0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`，包含新成品缩略图接口及上传后台分析的连接池占用修复。历史318960...不用于部署。
- 实际已完成：隔离后端778 passed / 1 skipped；前端build/lint成功（4条已有warning）；本地真实PG/API/Nginx业务、浏览器交互与容器重启持久性验收。均不能当作远端结果。
- 新部署驱动又在全新本地namespace `lensflow_s1_7944481a0833217a` 实测通过：PG16.15、UTF8/C/C、迁移d0f2a4b6c878、非超级用户、3个合成订单/3张原图。证据 `artifacts/staging-deploy-v3/remote-operator-local-02/result.json`；该轮容器按归属停止、卷保留。
- 部署工具 **539 passed in8.99s**、Ruff通过；日志 `artifacts/staging-deploy-v3/h02-tools-tests.log`、`h02-tools-ruff.log`。首次因本机资源不足而未启动服务的证据保留。

## 2. 精确目标、SSH及新H02期限

| 项目 | 唯一允许范围 |
|---|---|
| 主机 | `root@8.138.5.87:22`，主机名 `iZ7xvc6kgcbss4vkj304raZ`，Ubuntu24.04/linux-x86_64 |
| ED25519 | `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`；严格known_hosts校验 |
| 会话1 | 上传、部署与验收：至多1连接、1次本机无回显密码输入、1800秒 |
| 会话2 | 仅部署成功后观察与浏览器隧道：至多1连接、1次密码输入、3600秒 |
| 总期限 | 明确H批准时起最长4小时；执行前写绝对UTC issuedAt/expiresAt；过期/中断/失败均不自动续期或重连 |
| 隧道 | 第二会话仅 `127.0.0.1:18000 → ECS127.0.0.1:47115`，不监听公网 |

新入口必须显式--plan-id remote-deploy-02；旧CMD在读取新grant前拒绝，不能意外消费后续预算。密码只由Windows原生OpenSSH在本机交互读取，不发送聊天、不经Python读取、不记录。入口 `scripts/staging_deploy_v3/run-approved-deploy-02.cmd`、`run-approved-watch-02.cmd` 与同一本地Python可执行文件一同封存。源码、程序、解释器、SSH客户端、known_hosts、入口、scope、归档与本文件SHA改变即拒绝；预算在尝试连接前记账。

## 3. 允许新增的远端对象

| 对象 | 精确值 |
|---|---|
| 新根目录 | `/opt/lensflow-staging-v3`，必须原先不存在，root所有0700 |
| namespace | `lensflow_s1_923ca8c9fdd07d74` |
| owner标识 | `s1-owned:c9435f740c44367df7c1859817a393afd6210520688472c7225799c1b781ad99`（不是密码） |
| 独立Engine | 根目录内 `engine/bin`、`engine/data`、`engine/exec`、`engine/cli`、`engine/dockerd.pid` |
| 唯一socket | `/opt/lensflow-staging-v3/engine/docker.sock`，root组；不创建全局socket/TCP daemon |
| 新unit文件 | `/etc/systemd/system/lensflow-v3-923ca8c9fdd07d74.service`、`/etc/systemd/system/lensflowv3923ca8c9fdd07d74.slice` |
| 新enable link | `/etc/systemd/system/multi-user.target.wants/lensflow-v3-923ca8c9fdd07d74.service`，仅业务验收成功后创建 |
| 容器 | 本namespace的db、一次性migrate、api、proxy，另一次性有界operator |
| 卷 | 本namespace后缀 `_pgdata`、`_media`、`_thumbnail_cache`，仅独立Engine data-root内 |
| 网络 | 本namespace后缀 `_isolated`（internal）、`_edge`，依次 `172.30.240.0/28`、`172.30.240.16/28`；重叠即停止 |
| 发布端口 | 仅 `127.0.0.1:47115 → proxy:8080`；PG5432/API8000不发布到主机 |
| PG数据库/应用角色 | `lensflow_s1_923ca8c9fdd07d74_app`，必须新空库、独占最小权限角色 |
| PG初始化管理角色 | `lensflow_s1_923ca8c9fdd07d74_admin`，仅新PG容器内部 |

允许在新根目录写已封存archives/bundle/tools、身份、0600私密运行材料、日志与验收证据。密码/JWT现场随机生成；不上传开发.env、开发库或真实照片，不把秘密放URL/命令参数/公共证据。operator通过stdin接收设置，仅只读挂载源媒体。

仅针对上述新unit写文件、执行一次systemctl daemon-reload、start本service，成功后enable本service。Staging独立于SSH持续运行；合成登录在绝对期限失效，但服务/数据/卷保留。不会重启整机；整机重启、长期运行容量及公网发布不在本H范围。

## 4. 固定离线输入

| 输入 | 字节数 | SHA256 |
|---|---:|---|
| 候选tar | 428165120 | `1f32d4eabc1fc2bf3a99e11b2c64d384d620f4ce99f2e9082ab0a64f22d3dbc6` |
| API Docker archive（tar内） | 165304320 | `2fadcd45be376460387be9d012877a1697d86759a4d2ff04f9998af7a3acdcf8` |
| PG Docker archive（tar内） | 116749312 | `f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3` |
| Nginx Docker archive（tar内） | 26977280 | `634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6` |
| Docker29.9.2官方静态tgz（tar内） | 86374273 | `9ac225999fd5e863f7694c728ef23d480616b1e5639328fa309befd4243d69eb` |
| Linux Compose5.6.1（tar内） | 32676477 | `47737f4236e6d3ccea7291995203f8f018058783b4c3a9469119811a0b5db8c0` |
| 12文件操作工具tar | 163840 | `4f4ca89d112dab586a59ebf8545bedb207bb0ee7e8519b5e2e9a8958d4bf99a2` |

候选18个普通成员，无秘密/DB/媒体。Docker官方HTTPS来源已核验，未另行验证发布者签名；Compose来源为已签名DockerDesktop CLI ISO记录。两者已本地真实验证版本，未在ECS执行。不apt/yum安装、不联网拉镜像、不运行curl|sh或远端构建、不安装全局Engine或更改镜像加速器。

API本机构建Engine ID为 `sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`，config digest为 `sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840`。导入后重新保存验证config/rootfs diffIDs/源码/linux-amd64并建立实际ID映射，不混淆ID。三镜像完整身份、候选manifest与每个工具SHA绑定在 `evidence/remote-deploy-02/plan.json`。

## 5. 资源与原服务保护

重新初检至少4CPU、总内存12GiB、MemAvailable4GiB、根盘可用20GiB；运行中至少MemAvailable2GiB、盘可用12GiB。新增磁盘按 **8GiB规划预留**（重复归档/解包/静态程序/导入与re-export/PG/合成媒体/日志），不是实测远端峰值或硬配额；阶段实测门槛不通过即停止，不删除数据满足门槛。

slice上限3GiB/CPU200%/512tasks/swap0；daemon768MiB/CPU50%/256tasks。API768MiB/1CPU/96pids、PG512MiB/0.5CPU/96、proxy64MiB/0.25CPU/48；先运行后退出的迁移768MiB、临时operator256MiB/0.5CPU/64。单worker/render slot、DB池2+0、PG连接20。容器非root/只读/drop ALL/no-new-privileges/有界tmpfs和日志。

daemon固定禁止管理iptables/ip6tables、forwarding与masquerade，不创建默认docker0；只建批准桥接网络/路由及回环userland proxy。比较防火墙规范化哈希、转发值与原路由。原规则阻断桥接时停止报告，不修改防火墙/转发作为workaround。

逐阶段和观察会话核查原nginx/mysqld/postfix/dovecot/ssh状态及重启计数，原22/25/80/143/443/993/3306监听、身份/bootID、未知Docker/containerd及socket、CPU/PSI、OOM/swap、磁盘。CPU busy≥85%、memory.some avg10≥1%、cpu.some avg10≥20%、io.full avg10≥10%、OOM/swap增长等即停止。

初始发现已有Engine/containerd、目标目录/unit/端口、子网重叠或未知资源即停，不接管。原服务/监听、防火墙/转发、非批准路由或身份变化即停。共享MySQL成功SQL、公网CDN技术健康未验证，不标通过、不额外探测凭据。两次会话结束后没有持续监控或24小时容量验收。

## 6. 执行与业务写入范围

1. 固定主机身份、当前原服务与资源初检；不通过则无部署写入。
2. 创建新根目录/owner，上传两tar，白名单/大小/SHA解包，拒绝link、额外成员、路径穿越。
3. 根目录内安装静态Engine/Compose，新service/slice启动；复核原服务/规则。
4. 离线仅导入3个批准镜像，重新保存核对身份与实际ID；解析并验证实际Compose配置。
5. 启动新PG，确认当前库/角色/owner/marker、非超级用户及空业务表后，仅该库迁移到d0f2a4b6c878。
6. 启动API/proxy，验/health、/ready、OpenAPI和新成品缩略图契约；业务走真实登录/JWT/API，不注入token绕过登录。
7. 仅建四个namespace专属合成摄影师/客户账号，无admin。至多3个合成订单、3张640×360合成原始JPEG，验证上传、订单归属、像素预览/导出、草稿CAS、成片/RetouchVersion、列表/缩略图、原图hash及权限。
8. 其中独立合成订单允许正式Delivery和MediaGrant测试，仅本库合成记录/衍生文件。不通知真实人、不发SMS/mail/Webhook，不触真实订单。受限并发[200,429]→200，非压力测试。
9. 业务通过才enable新service持久运行、保存证据；CLI成功仅为bounded E2E，再进入会话2。
10. 会话2重验原服务/Staging，建立唯一回环隧道；本机独立测试Vite接入，浏览器真实登录并验订单照片/分析、切图/草稿/成片/缩略图/权限/Console，截图本机保存。未执行项目保留NOT_VERIFIED。

观察每轮完整采集并比较保护快照，每15秒输出一条有界摘要（完整快照SHA/资源摘要/三容器健康），单条完整帧最多6144字节；一小时时钟模拟实测240轮、含ready/result共242帧、总量低于2MiB。该测试验证输出预算，不是ECS连续运行一小时证据。

观察期间只在本namespace内编辑/保存/访问已有成片，不扩大订单/原图/正式交付数量。本地不改产品前端源码、设计系统、粒子或其他客户端。

## 7. 止损和保留

失败写本根目录safety-stopped.json阻止launcher自动重启。只在容器labels/namespace/owner/源码/镜像/cgroup确认后停止本轮容器；只在本unit/slice完整内容SHA、root归属及enable link精确匹配时stop/disable本service。发现外来容器则拒绝停止daemon，不扩大对象。

止损预留90秒。不down -v/prune/rm -rf/drop现有库/清未知对象。保留本轮卷、归档、日志、失败证据；失败停止，不自动重试/换端口/子网/修共享服务。归属或停止无法确认明确报NOT_CONFIRMED。该止损不等于删除全部新增文件；新根目录和unit文件可能保留待复核。

正常结束关闭隧道，保留已验收Staging；长期容量、整机重启、公网CDN及未完成日志检查均不宣称通过。超范围问题报告等待新决定。

## 8. 批准含义

本H只批准本文件及封存机器计划：全新独立PG/Engine、回环47115、两次SSH、最长4小时、四个受限账号/限定合成Delivery、严格归属止损。其他项目、共享MySQL、原网站/邮件/CDN/DNS/安全组/云资源写入始终排除。

明确H答复后才生成grant.json，绑定答复引用、plan SHA、绝对UTC起止；随后用户在本机CMD输入SSH密码。当前没有grant，两个入口不会连接。

## 9. 相对H01的工具修正与不确定性

仅修复部署工具，不改产品镜像、后端业务或三镜像候选。保护服务的五字段及numeric NRestarts要求不变；Docker三个unit需完整四公共字段，counter可缺省但有则验证，缺失不伪造0。全部三个unit必须明确not-found/inactive/dead；任何空/部分/重复/未知/非法/已安装或活动状态均拒绝，进程/socket及其他健康门槛保留。错误码分别标记保护服务或Docker解析阶段，不输出native原文。

这些兼容性回归已在本地通过，但H01具体native触发块未记录，不能声称已从服务器复验修复。新连接仍可能因真实主机状态或其他门槛停止；停止后不重连、不修原服务、不放宽门槛，保留结果等待新决定。纯测试不替代真实ECS验证。
