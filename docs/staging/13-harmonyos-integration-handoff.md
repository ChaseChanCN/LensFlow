# HarmonyOS 交接

HarmonyOS只读。实际 ACTIVE_CONFIG=MOCK_CONFIG，DEVELOPMENT_CONFIG/TEST_CONFIG/PRODUCTION_CONFIG的origin仍为空。其apiUrl会追加/api/v1，因此origin必须是获授权HTTPS站点，不带路径、凭据、query；不要重复/api/v1。

后续两端应核对同一服务origin、合法认证后相同User ID，再核对Order/Photo/Selection revision/Delivery。两客户端使用旧revision竞争，失败端读detail.current，明确审查合并后提交；不能静默覆盖。媒体保持MediaGrant header与原比例。

本轮证据只证明后端独占库/TLS，未操作鸿蒙真机，也未改变客户端信任设置或Mock配置。真实平台身份和公网证书缺条件时不能进入Live业务验收。
