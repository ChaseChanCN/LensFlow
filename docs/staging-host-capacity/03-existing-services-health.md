# S1-Host-Capacity — 原业务健康边界

网站、MySQL、邮件整体均为 NOT_VERIFIED。SSH 的一次固定身份登录为 VERIFIED_HEALTHY，范围仅限本次连接。

实测 nginx、mysqld、dovecot、ssh 为 active/running；postfix 为 active/exited，且存在 master 进程。没有观测到已允许服务 active=failed。sshd.service not-found 不代表 SSH 不可用，实际服务为 ssh.service。

这些是服务和进程元数据，不能代替 HTTP、SELECT 1、邮件协议/证书检查。未取得原网站准确域名、数据库准确允许连接方式、邮件协议与队列范围，未执行任何业务探针。不能据此签发 VERIFIED_EXISTING_SERVICES，也没有证据宣称原业务已故障。

后续最小只读包：用户给定域名每站 DNS+一次验证 TLS 的 HEAD（不追踪未知域名）；MySQL 准确 socket 的一次 SELECT 1，禁用 defaults/login-path 和继承环境凭据，失败停止；邮件只读协议/证书与脱敏队列计数，禁止内容/发送。须另核准程序、预算和时窗。任一重要业务异常即 EXISTING_SERVICE_RECOVERY_PRIORITY。
