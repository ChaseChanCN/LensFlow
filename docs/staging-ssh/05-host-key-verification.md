# S1-SSH — 主机密钥

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

当前指纹由本轮用户在可信控制台重新提供；不是直接沿用历史授权。既有known_hosts的ED25519公开记录与其一致，只复制该公开记录到主项目.cache/staging-ssh/approved-host-01.known_hosts。未复制任何用户私钥。

实际Native握手再次匹配当前SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw，随后认证root并核对hostname `iZ7xvc6kgcbss4vkj304raZ`。主机密钥与基本身份VERIFIED；未查询云控制台实例元数据、磁盘回滚范围。原known_hosts和用户config前后SHA均保持。
