# S1-Host-Capacity — 正式条件推荐

TECHNICALLY_PREFERRED：独立Staging，2核4GiB/80GiB起始询价候选，x86_64且与冻结linux/amd64镜像兼容。

LOWEST_PRODUCTION_RISK：独立Staging，不共享网站/MySQL/邮件资源。

LOWEST_VERIFIED_COST：PRICE_NOT_VERIFIED，不能评选。

SIMPLEST_OPERATIONS：从LensFlow生命周期/失败回退看独立机更简单；从总主机数量看原机升配较少，两者不可混为一个成本结论。

备选：原ECS4核8GiB，并补齐磁盘、原业务峰值、恢复点、停机与真实费用门禁。2核4GiB原机方案不首选。新机4GiB若导入/运行预算不合格，比较独立8GiB真实报价，而不是压缩已验证应用。

RECOMMENDED_NEXT_ACTION：取得同口径账户报价/库存，选择资源方案，再单独批准预算与资源准备。当前结论为CAPACITY_RECOMMENDATION_READY（条件性）和PARTIAL_ACCEPTANCE，不是规格保证、部署或购买批准。
