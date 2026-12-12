# lensflow.icu后续HTTPS条件

仅保留lensflow.icu与Let's Encrypt意向。本轮未查询DNS、调用ACME、访问80/443、申请证书、开放端口或修改站点。部署位置尚为暂定建议，不进入实际HTTPS配置。

选择运行位置后，另行核对域名管理权/当前解析/既有站点、80/443归属、允许来源、密钥与测试媒体保管、ACME验证方式、证书续期影响和回滚。不能停止原Nginx进行standalone签发，也不能为小程序测试影响现有网站。DNS-01凭据不能进仓库。

公网代理仍需JWT/me、header-only MediaGrant、私有no-store、禁止公开媒体目录/URL凭据/意外3xx，保持订单/CAS/交付权限。公信证书和可达性独立验收，回环开发CA不是微信合法HTTPS。

微信request域名、AppID与后端对应、手机号权限/额度/协议、HarmonyOS信任和真实设备均属后续条件；不能因为本地HTTP或旧TLS业务链通过就输出WECHAT_LIVE_READY或S2通过。
