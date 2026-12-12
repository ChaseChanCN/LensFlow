# S1-SSH — 成功与失败路径对照

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

| 维度 | 用户成功路径 | Codex路径 |
|---|---|---|
| 执行环境 | 用户确认Windows原生终端 | Windows宿主PowerShell7.6.5/Win32NT |
| 客户端 | 系统OpenSSH9.5p2 | 前次Paramiko5.1.0；本轮改用同一系统OpenSSH |
| 目标 | root@8.138.5.87:22 | 前次与本轮均为同一字面IP/端口/用户名 |
| 配置 | 默认用户.ssh/config | 前次库未消费OpenSSH配置；本轮读取同一配置，额外收紧安全参数 |
| 代理 | 成功命令无-J，配置无ProxyJump/ProxyCommand | 当前本机路由接口Meta；未分析进程分流或历史公网路径 |
| 认证 | 原生认证 | 前次未进入认证；本轮原生password认证成功 |
| Host Key | 当前控制台ED25519指纹 | 本轮实际握手匹配SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw |
| 结果 | 人类确认登录成功 | 前次banner EOF；本轮exit0并取得真实基线 |

本次成功说明Native执行路径可用。没有重试Paramiko形成同时窗对照，也未取证历史网络分流规则，故前次EOF具体原因仍NOT_VERIFIED。无需为Python库修改服务器。
