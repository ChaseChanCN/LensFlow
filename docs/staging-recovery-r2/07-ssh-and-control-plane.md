# SSH与控制面

本轮SSH连接0、会话0、命令0、控制台访问0。当前banner与sshd健康未核验。历史TOFU pin为 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，不等同带外核验。

后续先控制台，必要时单独批准SSH。通过独立可信渠道确认主机身份和host key，再使用一个会话、一次尝试、connect/banner/command各≤10秒及明确总命令预算；不重试、不并发、不后台探针。再次SSH_BANNER_TIMEOUT立即停止SSH路径，转控制台，不改sshd、网络或防火墙。

本轮工具仅离线JSON校验，不能连接SSH，也不能通过传入shell/Docker字符串变为执行器。缺host key、错key、空目标、多会话、重试、过期/超预算和LEVEL 1写入请求均有合成测试。source/time/exit缺失的状态不会标PASS。
