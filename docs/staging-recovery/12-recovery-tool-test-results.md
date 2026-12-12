# 本地工具测试结果

状态：`VERIFIED_LOCAL_TOOLS`。最终新增用例 **131通过、1跳过、0失败、0错误**；既有S1操作门禁 **18通过**。Ruff lint、format检查及14个Python文件的AST/compile语法检查均通过，命令退出码0。源码候选16个新工具/配置输入与本地文件逐字节绑定，归档成员SHA、整体source SHA及压缩包SHA均已复核。

| 验证 | 命令/证据 | 结果 |
|---|---|---|
| 新工具安全测试 | `python -m pytest scripts/staging_recovery/tests -q -p no:cacheprovider --confcutdir=scripts/staging_recovery/tests --junitxml=docs/staging-recovery/evidence/tool-tests-release.xml` | 131 pass / 1 skip，exit0 |
| 既有门禁 | `python -m unittest discover -s scripts/staging/unit_tests -v` | 18 pass，exit0 |
| Lint | `ruff check --no-cache --config backend/pyproject.toml scripts/staging_recovery` | exit0 |
| 格式 | `ruff format --check --no-cache --config backend/pyproject.toml scripts/staging_recovery` | 14文件，无需调整，exit0 |
| 语法 | AST解析及compile，不执行、不落pyc | 14文件PASS，见syntax-release.json |
| 实际CLI拒绝路径 | 资源基线缺失、没有远端授权的模拟请求 | 均exit2，符合预期，见refusal-command-results.json |
| 冻结文件 | audit_frozen_evidence | 历史165+冻结引用5全部匹配 |
| 本地候选 | package_candidate、candidate-verification.json | 成员/包SHA与当前16个输入匹配；未构建部署 |

跳过项为Windows不允许创建真实符号链接的OS权限用例；同一拒绝逻辑的模拟链接测试通过，实际OS符号链接集成仍 `NOT_VERIFIED`。没有用跳过隐藏业务失败。

覆盖：文件变化/缺失/路径穿越/重复JSON/非有限数；三版本和当前版本未知；owner/namespace/OID/marker/socket/卷错误；无授权、只读写入、空SSH/错误host key/超时/会话并发/任意命令；不完整备份及未知服务器状态拒绝；资源缺失/低内存/Swap/CPU/I/O/磁盘拒绝；私钥/JWT/code/proof/大小写凭据字段脱敏；64位证据哈希保持原样；候选配置不能扩展监听、改变健康检查命令或关闭数据库持久性；归档穿越/链接/重复/私钥/变更成员拒绝；确定性打包和防覆盖。

新工具测试的socket/DNS/process入口被替身拒绝；测试使用合成JSON与临时文件，不连接真实服务器、数据库或平台。既有门禁使用本地主项目.cache内短期合成夹具并由原测试清理，无真实凭据/业务库调用。初次lint与各轮测试日志保留，最终权威结果为 `tool-test-results.json`、release XML/log、两个release检查log。

后端app/tests和业务规则未变，本轮不启动PostgreSQL或重新执行698项后端/173+28项PG历史验证。它们只按S1冻结结果列为历史证据：698通过/159跳过、PG173通过和新增PG18 28通过；PG16额外并发结果仍未核实。未运行Docker/Compose或镜像构建，静态YAML不等于原生Compose验收。
