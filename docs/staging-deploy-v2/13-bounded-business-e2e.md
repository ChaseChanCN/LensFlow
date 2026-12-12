# S1-Deploy-V2 — 受限业务E2E

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

本轮服务器Booking→Delivery、CAS409、MediaGrant下载均NOT_EXECUTED，合成客户和业务写入0。上一轮本地Docker的36请求及4308字节JPEG SHA保留，不转换为远端验收。

未来门禁与Level3通过后复用镜像内已验证workflow，只允许3身份、1Booking/Order、1–3小JPEG、1CAS冲突、1正式交付；不新增公开fixture路由、不调用真实短信/微信、不开展并发PG或大文件压力测试。
