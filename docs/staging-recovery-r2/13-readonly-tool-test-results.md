# 只读工具本地测试结果

VERIFIED_LOCAL_TOOL_TESTS：R2新增107项全部通过；加S1-R回归共238通过、1跳过、0失败、0错误，exit0。既有S1操作门禁另18项通过。23个Python文件（R2新增9个）的Ruff/格式/AST和compile检查通过；不生成pyc，不执行数据库或远端操作。

实际命令：

```text
python -m pytest scripts/staging_recovery/tests scripts/staging_recovery/r2/tests -q -p no:cacheprovider --confcutdir=scripts/staging_recovery --junitxml=docs/staging-recovery-r2/evidence/all-tool-tests-release.xml
python -m unittest discover -s scripts/staging/unit_tests -v
ruff check --no-cache --config backend/pyproject.toml scripts/staging_recovery
ruff format --check --no-cache --config backend/pyproject.toml scripts/staging_recovery
```

覆盖无授权/伪造JSON/错目标/过期/超预算/LEVEL 1写入升级，SSH空key/错key/超时/重试/多会话，独占daemon/owner/namespace/socket/project/卷/OID错误及重名/不存在容器，原始inspect凭据拒绝，PG只读/五查询/超时/回滚关闭/身份/schema/WAL异常，旧快照/无基线/低内存/Swap/I/O/磁盘/原服务异常，缺来源/时间/exit、未执行不PASS、脱敏拒绝保存和历史文件漂移。

新测试对socket/DNS/subprocess入口设拒绝替身，只用本地合成JSON/临时文件；继承哈希测试只读取冻结公开文件。实际CLI对无授权和未执行观测均exit2，符合预期。R2输出只允许create-only新目录，不接受远端模式或任意shell/Docker字符串。

跳过项是原S1-R Windows真实符号链接创建权限用例，模拟链接拒绝通过；R2新增无跳过。初次两项长行lint错误及各轮日志保留，最终以release日志为准。未重跑完整后端、PG、Docker或媒体业务验收，因为本轮未改业务或部署。

证据为tool-test-results.json、release-validation-commands.json、all-tool-tests-release.xml/log、lint-release.log、format-release.log、cli-refusal-results.json和local-tool-source-bindings.json。后者绑定本地工具字节，不是应用部署SHA。
