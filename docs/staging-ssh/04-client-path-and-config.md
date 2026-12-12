# S1-SSH — 客户端与配置

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

读取默认C:/Users/Chase/.ssh/config（仅Host/HostName/User指令，保存SHA及必要字段），没有替换用户主机别名；用户本来使用裸IP，本轮同样使用该IP。额外HostName/ProxyNone固定值与已确认有效配置一致，防止静默转向其他主机。

安全参数StrictHostKeyChecking=yes、仅ED25519、UpdateHostKeys=no、一次连接/密码提示、无agent转发、清转发、无ControlMaster/持久复用。未使用StrictHostKeyChecking=no、/dev/null信任库、sshpass或密码环境。

父Python进程只监督原生ssh.exe；不读秘密stdin，stdout仅解析受nonce约束的只读JSON，stderr仅保留事件分类。Windows密码提示可能直接写CONOUT而非stderr管道，因此原始result的passwordPromptObserved=false仅指wrapper未捕获该提示；工具终端实际显示提示，完成一次不回显输入并认证。
