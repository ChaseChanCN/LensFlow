# HTTPS 与反向代理

实际 Nginx 同时提供服务器回环 HTTP33829 与 TLS49183。TLS 使用两天有效的专用开发证书，显式指定 CA 并验证 localhost/proxy/IP SAN；未关闭 TLS 验证、未安装全局信任。级别 VERIFIED_LOCAL_TLS / LOCAL_TLS_ONLY，不能称为微信合法公网HTTPS。

Nginx 不替换 Authorization、不缓存私有响应、不拦截API错误为HTML登录页、不添加授权query。私有媒体响应头经过规范化以避免重复 nosniff。访问日志只含 request_id/status/duration，错误日志不记录请求URI/header。

真实修复：只读Nginx全部temp目录；媒体同级缓存独占卷；proxy source label 与发布绑定；internal-only 网络实际没有端口映射，故只让代理增加独占 edge 网。宿主转发和全局防火墙策略不改。

公网还缺明确域名/DNS权、证书方案、访问来源及数据/密钥保管要求。原80/443未动，未申请公网证书。当前SSH不可达需复核最终运行状态。
