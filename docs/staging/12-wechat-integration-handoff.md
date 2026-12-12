# 微信端交接

本轮微信工程只读，仍是 Mock、空 apiBaseUrl。将来获授权的配置是 HTTPS origin 加 /api/v1（以微信 HttpClient拼接规则核对），不能填写服务器回环地址或把开发CA当公信证书。

必须核对合法request域名、AppID与后端应用一致、微信手机号主体资格/额度、审核后的client-account-v1。后端微信/SMS目前关闭。200TokenResponse仍需独立候选Bearer调用me；202注册/关联proof单次、内存短期保存；网络未知不重放code/proof。

MediaGrant只放header，返回download_path为/api/v1/customer/media，严禁query。现有微信私有传输平台验收门禁不能因为S1代理200而解除。开发者工具 `_wx_redirect` 与3xx行为仍需iOS/Android独立验收。fixture ID不是可绕过认证安装的会话。

实际创建预约用 POST /api/v1/bookings；客户列表用 GET /api/v1/customer/bookings。完整当前契约见 [openapi.json](openapi.json) 和主项目 [微信认证契约](../wechat-phone-bridge/client-contract.md)。
