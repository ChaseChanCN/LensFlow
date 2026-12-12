# S1-Deploy-V2 — 工具回归

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

最终实际结果：637 passed、1 skipped，Lint通过；命令、退出码和日志见test-results-final04.json。原511通过/1跳过套件全部回归，新增126个合成case。Windows测试符号链接权限导致1项跳过，未标通过。

覆盖固定归档、空RepoTags、导入config/manifest/RootFS、错误架构/ID、Compose意外pull/build/公网绑定/一槽池、授权时窗预算/级别/目标/注入、主机/导入预算、原服务失败、owner/卷/CID、URL凭证/3xx/503与无重试，以及SSH错误key阻止认证、无授权不联网、传输日志脱敏。继承套件覆盖OCI损坏、私钥/env泄漏和新库owner/marker/OID/revision等。

首次新增测试因与旧test_safety同名发生collection失败，改为新tests包命名空间后通过；未删除旧缓存或覆盖失败记录。真实SSH库曾输出不含凭据的banner异常栈，后续版本抑制该logger并通过替身测试；没有重连服务器验证。

补充安全核验：MySQL --no-defaults仍可能读取.mylogin.cnf，因此准备命令显式--no-login-paths、MYSQL_TEST_LOGIN_FILE=/dev/null，并使用不继承MYSQL_PWD/MYSQL_HOST的最小环境；不支持该选项的客户端失败即保留NOT_VERIFIED，不降级重试。该命令本轮未执行。依据：[MySQL官方配置文件选项说明](https://dev.mysql.com/doc/refman/8.4/en/option-file-options.html)。
