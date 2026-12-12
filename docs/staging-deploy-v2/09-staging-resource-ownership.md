# S1-Deploy-V2 — 资源归属

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

本地Compose namespace为`lensflow_s1_1cf486403a4c2045`；owner与source标签、精确三个Container ID和镜像均核验。实际HostConfig已从停止后的独占Engine元数据提取：API256MiB/0.5CPU/64PIDs、PG160MiB/0.5CPU/64PIDs、proxy32MiB/0.25CPU/32PIDs；非root、只读、无自动重启，PG不发布端口，proxy配置127.0.0.1:47115。创建状态不代表已监听或运行。

卷/网络名称与挂载见local-owned-resources-detail.json，位于本地新Engine根；容器环境中的随机合成启动值未导出到报告/包，但仍存在于保留的Docker配置。远端没有创建namespace、库、卷或网络；旧S1残留未查询、更未清理。
