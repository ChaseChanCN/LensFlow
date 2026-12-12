# 备份、恢复与清理

backup.py验证独占Compose归属和DB owner/marker后，只备份该应用库；输出SHA/大小，dump只放忽略的私有runtime目录。恢复总是创建全新scratch空库，核对OID/owner/comment，pg_restore --no-owner，再核对revision；清理只删该scratch。

服务器新scratch恢复复验：PASS，head c9d1e3f5a767，原应用库未覆盖，scratchCleaned=True。前一次工具超时结果保留NOT_VERIFIED，没有把丢失的结果改成成功。另一本机实测比较了users/bookings/orders/photos/submission/tasks/delivery全部计数。

down命令只stop保留卷；没有执行compose down -v。应用镜像/Compose回退与数据库回退分开，已有WechatIdentity时有损降级会拒绝。持久S1数据和失败资料保留，未知远端PG16测试状态不能擅自清理。服务器重启恢复、长期合成业务行/文件清理尚待单独验证。

本机早期失败遗留的4个数据库已额外复核：独占cluster数据目录、回环地址、原失败DROP日志、OID/owner/comment逐个匹配后清理，剩余非模板测试库为0。见 evidence/local-owned-failure-cleanup.json；未按通用名称批量删除。
