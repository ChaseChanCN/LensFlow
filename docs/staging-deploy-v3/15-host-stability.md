# V3 稳定性与恢复边界

远端仅有约30秒、7样本的只读预检：CPU忙约2.465%，MemAvailable最低约13806MiB，memory/io PSI avg10=0，Swap未使用且无换入换出，OOM计数未增长。它不代表24h/7d峰值或远端部署后的稳定性。

本地运行前后及逐个容器手动重启后：三服务healthy，OOMKilled=false，RestartCount=0。手动restart成功不等于验证了异常退出自动恢复或生产整机重启。本轮未重启主机。

本地持久化实测见 `artifacts/staging-deploy-v3/local-restart-01/result.json`：三个订单、0.7EV草稿revision、两份成品媒体字节/SHA以及两份原图SHA前后相同。单点Docker stats约PG21.57MiB、API93.89MiB、代理3.238MiB；这些是恢复后单点，**不是处理峰值**。

候选配置声明unless-stopped和有界日志；尚未通过制造大量日志验证轮转，也未强杀API测试自动恢复。远端daemon/systemd恢复方案、无SSH会话持续运行、磁盘长期增长和原服务部署后健康均待H范围内验收。

当前本地合成登录绝对到期为2026-10-31 04:26:27北京时间。到期不会阻止health/ready启动，但合成登录和会话拒绝。不得静默延长旧窗口；保留本地容器不表示批准远端持续服务。

验收结束后已停止本轮三个准确归属的本地容器和5191 Vite，未删除卷、修改窗口或操作原演示服务。停止记录为 `artifacts/staging-deploy-v3/local-stop-01/`；前述healthy/RestartCount等均是实际运行和重启验收时的观测，不代表本地环境此刻仍运行。
