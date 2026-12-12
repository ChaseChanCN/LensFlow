# S1-Deploy-V2 — 上传与远端导入

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

远端上传文件0、字节0；远端导入镜像0。原四归档均保持原尺寸与SHA。新Engine测试中的post-import导出只为独立内容核验，保留在本地独占目录，不替换原交付。

远端开始前仍需准入与准确Level3、导入瞬态磁盘/内存预算、专属路径、新owner/namespace及目标Engine格式兼容验证。不能跳过SHA或在共享服务器build/pull未知镜像。
