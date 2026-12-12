# 本轮完成补充说明

- 宿主127.0.0.1回环Nginx的/health、/ready实际HTTP200；见evidence/run-03-host-loopback-http-corrected.json。初次附加探测错误要求/health响应包含source_sha256，实际契约只有status/app/env/version；该脚本断言失败已记录在attempt01，源代码/镜像未因此变更。第二次仅修正只读探测的预期，源码身份仍由镜像内容和精确容器标签核验，没有重放业务写入。
- 三个本轮成功批次服务容器最终均exited，OOM=false、RestartCount=0；原失败批次、镜像、构建缓存与合成卷保留。没有停止其他项目、删除卷或prune。
- “不持久化凭据”限于公开诊断、交付包、源码和报告。Docker为运行保存的容器配置自然含本轮随机合成DB/JWT运行值，停止的容器仍保留该配置；没有把这些环境值导出到报告或归档，不宣称Docker内不存在运行凭据。
- 最终511 passed、1 skipped中的skip为Windows当前权限不能创建测试符号链接；对应测试按平台条件跳过。并未把该项标为通过。
- 交付包包含Python运行时的已构建API镜像，未额外导出Python base镜像。使用已交付API无需重新构建；若在完全离线的新Builder重建，应先准备准确Python base digest。全新Engine导入后的官方repo digest名称恢复尚未测，不能盲目启动模板，须先独立验证。
- 旧无Builder报告和run-01资源阻断、run-02真实HTTP失败均保留。新source SHA仅用于本轮准确七文件修复版本；不复用旧f1864d的身份。
