# S1-SSH — 最终报告

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

取得：**VERIFIED_NATIVE_SSH_PATH、VERIFIED_AGENT_SSH_CONNECTIVITY、VERIFIED_REMOTE_BASELINE**。未取得VERIFIED_EXISTING_SERVICES或部署资源准入；当前HOST_RESOURCE_ADMISSION_FAILED。

| 必答项 | 实际回答 |
|---|---|
| 1 成功客户端？ | Windows系统OpenSSH：C:/Windows/System32/OpenSSH/ssh.exe，9.5p2，Microsoft有效签名。 |
| 2 Codex执行环境？ | CHASE-SURFACE\Chase，Windows原生PowerShell7.6.5；本次SSH未通过WSL或云Linux。 |
| 3 网络路径是否相同？ | 复用用户同一Windows客户端和有效配置；当前路由Meta。历史Paramiko路由/进程分流未取证，不能声称完整网络路径已证明相同。 |
| 4 地址与端口一致？ | 是，用户确认与本轮均root@8.138.5.87:22。 |
| 5 SSH配置相同？ | 本轮使用默认用户config；无-F替换，安全参数仅固定同一主机/无代理、严格主机密钥、清转发/复用和一次尝试。用户文件未改。前次Paramiko未消费OpenSSH配置。 |
| 6 代理或跳板？ | 无SSH ProxyJump/ProxyCommand；当前Meta网络接口是否按进程分流未审计，WinHTTP为Direct。 |
| 7 前次EOF根因找到？ | 没有。客户端实现/配置处理不同已证实；本轮Native成功，不足以排除时序、网络分流或协商差异，也不归咎sshd损坏。 |
| 8 是否更换执行器？ | 后续优先用已验证的Windows原生OpenSSH；Python仅监督进程，不承载远端SSH协议。 |
| 9 当前Host Key核验？ | 是，当前人类控制台指纹、既有公开信任记录和真实握手三者匹配。 |
| 10 新握手/登录成功？ | 是，password认证、root UID0、预期hostname均核对，Native exit0。 |
| 11 新Level1？ | 是，2026-10-25 12:07–12:37北京时间，1连接/1只读程序/90秒/一次密码输入；已用完连接预算。 |
| 12 远端只读检查？ | 完成身份、2秒双采样、根盘/inode和已安装服务/进程元数据。 |
| 13 原业务健康？ | 服务状态已取得；网站功能、MySQL查询、邮件队列/收发均未测，不能标VERIFIED_EXISTING_SERVICES。 |
| 14 资源状态？ | RAM1613.09MiB，可用617.03–636.07MiB，CPU61.31%，Swap0且无采样增量，根盘7.53GiB。仅短窗口。 |
| 15 旧Staging残留？ | 未知；本次批准不含Docker/残留，且原业务功能门禁未通过，未查询。 |
| 16 可进入资源准入？ | 有真实短时输入，但可用内存低于832MiB，CPU短样本高于既有50%门槛、CPU PSI一次高于5，峰值/daemon/导入预算也缺失；不能批准部署。 |
| 17 还缺什么？ | 功能检查准确域名/范围、MySQL批准连接方式、邮件检查范围、峰值资源/导入开销、回滚范围及必要残留目录的独立只读授权。新连接需新Level1；部署另需Level3。本轮停止。 |

实际新增代码为scripts/staging_ssh/；新增12份本轮文档与独立证据。主项目原有变更、两个客户端、旧镜像和637项供给链测试成果保持；只运行18项新的定向安全测试和原生本地fixture，未重建镜像/重做OCI或Compose。

应用V2身份保持`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。工作区保护和完整文件清单见evidence/workspace-before/after、changed-files、protected-roots。所有实际连接/采集由本轮证据支持，当前密码、私钥、DSN、JWT、业务内容均未写入公开输出。

本轮完成并停止，不自动开启第二连接或进入部署。
