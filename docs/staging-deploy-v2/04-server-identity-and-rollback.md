# S1-Deploy-V2 — 服务器身份与回滚

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

用户本轮提供8.138.5.87及阿里云控制台读取的ED25519指纹SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw。获明确新Level1后，于2026-10-24 22:48:51 +08:00发起唯一连接，22:48:57 +08:00关闭。

TCP连接后读取SSH协议banner时EOF；未取得远端host key、未认证、执行命令0。不能确认当前实例身份或SSH账户有效性。原remote-readonly-01.json不覆盖，分阶段脱敏解释见ssh-handshake-failure-analysis.json。

用户所述“阿里云处重置”未确定具体快照、执行时间、系统盘/数据盘范围和恢复点。ROLLBACK_SCOPE_NOT_VERIFIED；不能推断残留消失、数据完整或业务已恢复。
