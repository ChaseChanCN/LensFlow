# S1-Deploy-V2 — 受限HTTP Smoke

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

本轮当前任务业务HTTP请求0、服务器HTTP请求0；连授权范围内的HTTPS HEAD也未执行。没有/health、/ready或/auth/me服务器成功证据。

新增BoundedHTTP记录方法、路径模板、预期/实际状态、重定向、耗时和大小；不记录headers/body/token；最多40请求/120秒，503/3xx/超预算立即停止，无重试；URL凭证拒绝。自动测试使用合成传输替身，不计为真实HTTP。
