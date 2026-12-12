# S1-SSH — 受限连接结果

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

真实连接窗口：2026-10-25 12:09:57 +08:00至12:10:18 +08:00，总21.297秒（包含终端等待输入），资源采样约2.001秒。Native exit0，HostKey匹配，password认证成功，远端UID/GID0、username root及预期hostname匹配，返回VERIFIED_BOUNDED_REMOTE_BASELINE。

本轮未复现banner EOF；未做Paramiko再试/换IP/换端口。没有在命令行、环境变量或文件存密码，不保存原始banner/认证日志。固定只读程序仅内存执行，不上传文件；实际外部状态查询1次systemctl list-units。连接已关闭，未留下ControlMaster。
