# V3 HTTP Smoke

远端状态 **NOT_VERIFIED — NOT_EXECUTED**。没有向不存在的远端LensFlow API声称成功，亦未建立SSH隧道。

本地使用真实PG16/API/Nginx，实际登录四个受限账号，验证health/ready、JWT、订单、Catalog、Analysis、PhotoAsset、Draft、Preview、Export、PhotoRendition、Thumbnail、state过滤及私有内容。HTTP结果保存在本地E2E result的 `httpObservations`，含预期401/403/404/409/422；并发200/429及恢复200另存于 `business.boundedAdmission`。最新缩略图真实JPEG、最长边≤512、no-store/Vary Authorization/nosniff/SHA和授权后缓存读取均通过。

上述本地结果不能提升为 `VERIFIED_REMOTE_HTTP_SMOKE`。未来远端验收须使用准确批准的回环地址和合成身份，记录状态/字节/媒体SHA，不记录JWT或原始路径。
