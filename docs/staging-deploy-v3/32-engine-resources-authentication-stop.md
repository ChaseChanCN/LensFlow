# Engine资源调查第一次连接：认证失败

2026-11-01。evidence/engine-resources-01/diagnostic-result.json记录：AUTHENTICATION_FAILED、9.406秒、exit255、hostKeyVerified=true、authenticated=false、observations=null、connectionClosed=true、automaticRetry=false。

start记录2026-11-01 11:51:32.319810 UTC，即19:51:32北京时间。已消费一次SSH连接；远端Python调查未执行、Engine API未访问，没有任何Docker写入。不能把它理解成空Engine或资源冲突。

这是SSH认证拒绝，具体是输入、账号策略还是其他认证原因，现有投影不能区分；不能直接宣称密码错误。密码由原生SSH交互读取，wrapper没有读取或保存密码，用户不应向聊天发送密码。

原程序、plan、grant、start、result及审批记录保持原路径，不删除/重置记账。拟议的额外一次只读连接使用独立engine-resources-02证据目录、native_engine_resources_02及新的入口。相对原wrapper的差异仅为这三处本机路径/名称和scope文档路径，API程序和白名单不变。

本地运行retry wrapper隔离测试：61 passed in1.74s，Ruff通过；日志artifacts/staging-deploy-v3/engine-resources-attempt02-tests.log。没有重新构建API、修改前端、升级依赖或覆盖冻结归档，没有重做产品PG业务测试。

新计划仍须单独批准一次连接，不能以当前“有效期尚未结束”为由重复使用已消费的grant。准确范围见33。当前Engine ID/版本、容器/网络/Volume归属仍NOT_VERIFIED；第二阶段适配、第三阶段真实驱动复验、Level 3及远端部署尚未执行。
