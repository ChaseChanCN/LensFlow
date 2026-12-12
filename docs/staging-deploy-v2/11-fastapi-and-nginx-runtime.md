# S1-Deploy-V2 — FastAPI与Nginx

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

本轮远端API/proxy未启动。空白Engine验证了API实际非root源码/依赖探测，但业务API容器和Nginx仅created，不能标为运行验收。此前已确认的pool_size2/max_overflow0、PG max_connections12、单Worker全部保留，拒绝回退一槽。

实际Compose仅回环端口、PG无宿主端口、媒体不公开，config审核及创建证据齐全。未改原Nginx、80/443、MySQL、邮件或防火墙。
