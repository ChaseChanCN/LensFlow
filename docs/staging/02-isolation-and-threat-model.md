# 隔离与威胁边界

唯一写入工程是 LensFlow 主项目。微信、HarmonyOS 只读；它们可能共享 Git common-dir，因此没有切换分支、reset、clean、提交或推送。保护结果见 evidence/protected-roots.json。

S1 有独占 Compose 名称、随机资源 marker、数据库 owner/OID/comment、JWT、PG/media/cache 卷、内部网络与代理 edge 网络。资源名称本身不构成证明；迁移、备份及维护都核对归属。API 账户不是 superuser，测试管理员仅用于同一专属实例内新建一次性数据库。

公网/短信/微信/通知/OBS 默认不可用。当前私有媒体契约没有被放宽，用户文件不经公开目录或 query 授权暴露。服务器上原网站、邮件和 MySQL 不属于本轮资源。当前远端控制通道失效需要后续复核，不能据之前健康状态保证此刻可用。
