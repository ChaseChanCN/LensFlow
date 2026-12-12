# 工具与回归测试

RB新增66项合成测试全部通过。与S1-R/R2一起为304通过、1跳过、0失败、0错误，exit0；既有S1操作门禁另18通过。35个Python文件的Ruff、格式与语法检查通过。跳过仍是旧Windows实际符号链接创建权限项，RB新增无跳过。

```text
python -m pytest scripts/staging_recovery/tests scripts/staging_recovery/r2/tests scripts/staging_rollback/tests -q -p no:cacheprovider --confcutdir=scripts --junitxml=docs/staging-rollback/evidence/all-tools-release.xml
python -m unittest discover -s scripts/staging/unit_tests -v
ruff check --no-cache --config backend/pyproject.toml scripts/staging_recovery scripts/staging_rollback
ruff format --check --no-cache --config backend/pyproject.toml scripts/staging_recovery scripts/staging_rollback
```

覆盖未知/部分磁盘/快照恢复点/新写入保留、主机密钥/IP/实例变化、服务身份/健康、低内存与峰值/Swap/CPU/I/O/磁盘/daemon预算、残留不存在/部分/链接/owner/容器/卷、OID/owner/marker/revision/WAL/备份、数据时间点、三位置建议、云/DNS/ACME/部署无授权拒绝、跨平台旧source排序与源码/包哈希不符、env/私钥过滤和create-only输出。

新测试对网络/DNS/subprocess入口设拒绝替身，使用合成输入和临时文件；真实校验仅读取冻结公开源归档与指纹，不连接服务器、PG或Docker。18项旧门禁继续验证上下文私钥/env哨兵。没有全量后端/PG并发、镜像构建或媒体E2E重跑，不把本地测试当回滚后现场验收。

首次B重算差异的调查记录保留；最终已明确Windows/POSIX旧排序，不是损坏归档。最终证据为test-results.json、all-tools-release.xml/log、validation-commands.json、pytest-command.json、lint/format-release.log和工具source-bindings。CLI对范围未知和无回滚后授权保留退出2拒绝语义。
