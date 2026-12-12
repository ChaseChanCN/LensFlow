# S1-SSH — 既有服务状态

本轮只读远端连接1次、固定程序1个，已关闭；无自动重试、上传、部署或服务修改。证据以UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

nginx.service、mysqld.service、dovecot.service、ssh.service为loaded/active/running；postfix.service为loaded/active/exited，并观察到master进程。未发现允许名单中active=failed的单元。

sshd.service与exim4.service的not-found不是原业务故障证明：本机实际SSH单元为ssh.service，MTA观察到Postfix/master。没有据此安装、启动或重启任何服务。

进程RSS汇总和systemd状态仅为状态证据，不等于网站、数据库或邮件功能健康。没有HTTP、SELECT1、邮件队列/收发测试。VERIFIED_EXISTING_SERVICES未取得。
