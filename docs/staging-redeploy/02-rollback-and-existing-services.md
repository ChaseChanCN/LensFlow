# S1-RD — 回滚与原业务

生成于 2026-10-24T10:00:32.204651+00:00。

用户报告从阿里云控制台回滚。当前 SSH 独立指纹匹配，单次只读命令成功。快照时间、涉及磁盘、业务数据恢复点与一致性仍 NOT_VERIFIED。观察到 nginx/mysqld/dovecot/master/sshd 进程和监听，不能等同网站/数据库/邮件业务健康。没有域名 HTTPS/功能测试、SQL 或邮件内容读取。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
