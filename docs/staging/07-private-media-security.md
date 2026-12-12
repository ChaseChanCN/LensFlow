# 私有媒体安全

唯一媒体入口仍为 GET /api/v1/customer/media + Authorization: MediaGrant。没有接受 `_wx_redirect`，没有公开文件目录、对象存储跳转或 URL token。所有判断保留当前 User/Order/Photo/Delivery 归属与发布状态。

实际代理/TLS闭环验证缩略图、预览、B客户拒绝、未发布照片拒绝、query422、错误票据401及正式JPEG原始字节。6,291,456字节、2400×1800、源SHA与下载一致。Cache-Control private/no-store、Vary Authorization、nosniff、Content-Length/Disposition 均由实际响应核对。

PG专用套件另外回归过期、撤权、文件缺失/变化和跨客户边界。此处不把受控过期票据说成微信真机120秒实测，不证明微信不会跟随重定向。客户端平台验收清单保持其原有状态。
