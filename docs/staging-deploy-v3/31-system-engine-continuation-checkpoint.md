# System Engine Continuation：第一阶段审批前检查点

2026-11-01。继续现有S1-Deploy-V3，不重建产品，不执行旧独立daemon工具。当前仅完成新的Engine只读资源清单程序、本地测试与封存，等待新的单次只读连接批准。

## 冻结复核

实际重新计算Source与候选tar及其中三份Docker Archive的SHA：Source仍0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6；候选仍1f32d4eabc1fc2bf3a99e11b2c64d384d620f4ce99f2e9082ab0a64f22d3dbc6，三归档合计309030912字节，均与冻结MANIFEST一致。证据artifacts/staging-deploy-v3/engine-resources-preparation/product-freeze.json。

API Engine ID仍8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0，config digest仍68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840；未重建或覆盖归档，未升级依赖，未修改前端。另重新核对H02 wrapper、12个操作文件及两个入口，仍与封存计划SHA一致。H01/H02及unit核查证据均保留。

## 新实现

- scripts/staging_deploy_v3/engine_resource_program.py：stdlib Unix Socket HTTP，只读白名单GET，版本协商、固定字段投影、完整数量/截断/失败/未知归属、namespace冲突、文件系统磁盘预算。
- native_engine_resources.py、run-approved-engine-resources.cmd：复用已验证的原生SSH传输模式，但使用全新scope/plan/grant/output目录，旧预算不复用；继续封存Python/OpenSSH、import依赖、入口、pin/trust及范围文档。
- tests/test_engine_resource_program.py、tests/test_native_engine_resources.py：没有真实SSH、daemon或数据库操作的隔离测试。

正式scope见30。后续候选namespace lensflow_s1_0c7fcf11b75cf206只是冲突检查目标，尚未创建任何远端资源。

## 实际验证

`python -m pytest scripts/staging_deploy_v3/tests -ra`：**740 passed in11.37s**，日志artifacts/staging-deploy-v3/engine-resources-all-tests.log。

`python -m ruff check scripts/staging_deploy_v3`通过，日志engine-resources-ruff.log。覆盖只读GET限制、版本化接口、无关容器不删除、命名冲突、权限/socket失败、清单缺失/截断/数量变化、敏感字段不导出、低磁盘明确标记、输出超限保留身份并恢复未知状态，以及过期授权不记连接、文件SHA/新答复绑定。

这些是**第一阶段调查工具测试**；没有把mock误标为真实Docker部署、API迁移或第三阶段部署驱动验证。已经通过的产品PG业务验证保留，不为本次纯调查工具重复建库。

## 封存的单次只读申请

plan：evidence/engine-resources-01/diagnostic-plan.json。

plan SHA：**a6282151fbb8f963ba717ef47fefa01430aee7b3d77531c7c5ab742379245896**。

scope30 SHA：a006a037ec2c585c348cd1e22bf9dbddf9635d796c34cce447a5ab398a798333。

PROGRAM SHA：d31bfd4d48f20bffdcef3fea846566262fd127fa06a9e7b016a44866761fa39f，12131 UTF8字节；实际Windows命令17125字符，低于32767。早先未授权草稿因补充输出截断回归而保存在diagnostic-plan-superseded-01.json，没有grant/start，不是一次连接尝试。

当前未生成新grant，无新start/result，无新增远端连接。只读批准后才创建绝对UTC窗口并由用户在本机输入SSH密码。此次不是Level 3写入申请。

## 阶段状态

| 要求状态 | 当前判定 |
|---|---|
| SYSTEM_ENGINE_VERIFIED | NOT_VERIFIED：systemd/进程/socket已确认，但实际Engine ID、版本/API尚未查询 |
| ENGINE_RESOURCE_INVENTORY_VERIFIED | NOT_VERIFIED：程序/本地测试/封存完成，远端资源清单未取得 |
| SYSTEM_ENGINE_ADAPTER_VERIFIED | NOT_VERIFIED：须以实际Engine元数据适配，尚未开始部署驱动改造 |
| REMOTE_DEPLOYMENT_AUTHORIZATION_REQUIRED | NOT_VERIFIED：Level 3范围尚不具备生成条件，当前仅申请只读调查 |
| REMOTE_IMAGES_IMPORTED | NOT_VERIFIED |
| REMOTE_POSTGRES_VERIFIED | NOT_VERIFIED |
| REMOTE_FASTAPI_VERIFIED | NOT_VERIFIED |
| REMOTE_PROXY_VERIFIED | NOT_VERIFIED |
| REMOTE_BUSINESS_E2E_VERIFIED | NOT_VERIFIED |
| SERVER_STAGING_E2E_VERIFIED | NOT_VERIFIED |

下一步：新只读连接获批后取得Engine和资源事实；随后完成第二阶段适配及第三阶段本地真实复验，列全第三阶段的冲突/故障/止损覆盖；再提交含实际Engine ID、Socket、资源、归档、迁移和窗口的精确Level 3范围。准入未通过或归属未知时不写入、保留证据，不以当前只读授权推导出写入许可。
