# Health 与观测

/health只返回状态、app/env/version；/ready检查数据库schema与媒体/同级缩略图缓存的可读写性，不执行迁移，不请求短信/微信。缺缓存曾导致真实媒体503，因此新增回归确保Readiness能提前拒绝。

Staging日志只序列化受控字段：request_id、静态路由模板、status、duration_ms、version/process_id。未知库日志/异常不直接展开，Uvicorn access log关闭，SQL隐藏参数。Nginx同样不记录Authorization、query或原始body。

实际逐请求耗时保留在HTTP记录，不把53个混合业务样本包装成生产P95。容量仅做有界检查；额外PG16批次后SSH banner失联，不能推断是负载、网络或安全策略原因，必须带外复核。
