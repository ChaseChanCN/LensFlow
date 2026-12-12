# 授权范围与本轮执行模式

当前 `LOCAL_PREPARATION`，原因 `REMOTE_AUTHORIZATION_MISSING`。S1-R2明确写明提交Prompt不解除冻结；没有后续单独、具体LEVEL 1授权。因此远端连接、控制台访问、管理API、远端请求和命令均为0。历史服务器凭据不构成新授权，本轮不使用。

R2直接复用S1-R的READ操作白名单和validate_plan，不另建授权级别。补充检查准确目标、连接方式、单项资源/类别、绝对时间窗、总命令预算及PROJECTED_REDACTED_ONLY输出范围；只读请求夹带写入或升级LEVEL 2/3拒绝。CLI不接受可信人类上下文参数，JSON里的confirmedByHuman/reference不能自行取得真实权限。模拟上下文通过也只标为OFFLINE_PLAN_CHECK_ONLY，没有执行器。

未来LEVEL 1模板需填写：目标8.138.5.87；供应商控制台优先、具体获准操作员；准确资源和类别；开始/结束时刻与时区；请求/命令总数；输出字段与脱敏；明确停止条件。SSH还需独立带外host key、一个会话、一次尝试、connect/banner/command各≤10秒；当前这些必要条件尚未齐备。

首次申请宜仅覆盖控制台、原业务确认和一次有限主机摘要，不自动囊括Docker或数据库。各批次数量需用户明确，工具的保守最大20命令不是默认授权。没有批准观察窗时，不自行启动15分钟监控。

本轮不发起LEVEL 2/3审批操作，见authorization-status.json。是否后续批准应基于新的明确用户指令，不以本文、模板或模拟JSON代替。
