# V3 业务验收

远端状态 **NOT_VERIFIED — NOT_EXECUTED**。

本地独占合成库完成Booking→确认→Order→真实JPEG上传/分析→草稿CAS409→像素预览/导出→PhotoRendition保存→512缩略图→私有成品预览。另一专属合成订单完成selection/CAS、retouch、正式Delivery及MediaGrant下载与SHA核验。此发布只存在于本地随机测试库，不涉及客户或通知。

跨用户、跨订单、错误Token、非法size/state与越权Delivery均得到预期拒绝。原图存储文件处理前后SHA相同；不是仅比较数据库中的固定字段。

本地受限并发两次小预览产生200/429，稍后重试200，未扩大并发或取消限流。未作生产主机压力测试或高像素峰值证明。

未来远端正式Delivery仍需明确列入H合成范围；不得因本地流程已执行而推定远端发布已获准。
