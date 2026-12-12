# S1-SSH — 原生客户端发现

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

系统SSH为C:/Windows/System32/OpenSSH/ssh.exe，OpenSSH_for_Windows_9.5p2/LibreSSL3.8.2，Microsoft Windows签名有效，文件SHA已记录。用户明确确认成功命令只有ssh root@8.138.5.87 -p22。

ssh-G为本地配置展开，无远端连接；目标root/IP22一致，无ProxyCommand/ProxyJump，默认IdentityFile仅记录存在性，均未发现，未读私钥。ssh-agent服务Stopped/Disabled，未改变。

独立127.0.0.1临时fixture实际验证同一原生客户端/交互控制台输入，exit0且测试输入不回显；fixture私有主机密钥仅在内存，非长期凭据。此本地实验不是服务器验收。
