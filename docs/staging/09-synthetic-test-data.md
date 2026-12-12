# 合成测试数据

合成客户A/B和摄影师由受控CLI创建，调用现有密码hash/JWT函数，HTTP实际核验 /auth/me；没有 seed/debug HTTP路由。随机密码不输出，JWT/MediaGrant仅在进程内使用。业务步骤通过实际API推进，只有身份准备标记 FIXTURE_SETUP。

完整资源ID见 evidence/synthetic-data-manifest.json。TLS选定链使用一个数据库中的同一订单/照片/交付，不以独立库冒充跨端。历史失败批次合成资料保留；当前CLI不冒充能安全清理未来共享库中任意业务行。持久卷没有自动销毁，临时成功用例DB均有归属清理检查。

fixture User不是已完成真实手机号验证的客户；不得按称呼/联系手机号把真实微信身份强行绑定到该ID。真实客户端接入应完成合法认证，再驱动其本人测试订单。
