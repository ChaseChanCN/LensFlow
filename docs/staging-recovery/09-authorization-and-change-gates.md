# 授权与变更门禁

本轮只有离线工作授权，远端保持冻结。三个级别独立，不能向上自动继承，也不能用伪造JSON或“继续调查”替代真实人类授权。

| 级别 | 可申请范围 | 不包含 |
|---|---|---|
| LEVEL 1 READ_ONLY_DIAGNOSTICS | 有界主机/既有服务摘要、独占容器状态、限定脱敏日志、数据库只读catalog | 停止、重启、配置写入、部署、迁移 |
| LEVEL 2 SCOPED_RECOVERY | 用户批准的准确S1资源与动作，如停止已核实审计容器、启动必要服务、向新scratch恢复 | 新代码部署、公网入口、任意删除或生产变更 |
| LEVEL 3 DEPLOYMENT | 指定源码/镜像/容器重建/迁移/HTTPS等单项变更 | 原业务的隐含修改；不能顺带取得其他级别的操作权 |

每项授权需主机、动作、准确资源、来源引用、短期时间窗；LEVEL 2/3另需风险、当前备份/恢复验证、回滚和实测资源基线。一级检查过程本身须经用户批准，校验器不会获取真实授权或执行任何动作。当前host key仅TOFU历史pin，后续SSH还需带外核验。

离线计划校验白名单只接受语义操作名，不接收command/shell/script/argv。SSH设置不能为空，目标主机必须准确，连接/命令最长10秒，一个会话、一次尝试，banner失败后停止。输出 `OFFLINE_PLAN_CHECK_ONLY` 不代表 `REMOTE_READONLY_VERIFIED`。

身份validator核对名称、owner、namespace、专用socket/binary、目录marker、DB OID/owner/comment/revision和卷归属。离线输入通过不是真实采集证据。未知版本不能声称当前通过，未部署候选不能继承旧版验证。

实测预算缺失、服务器/原业务未知、备份不完整、只读请求夹带写入、域名条件不齐等均拒绝放行。预算直接重算原始测量，不能只传入一个“LOW_LOAD_REVIEW_ONLY”字符串绕过检查。当前实际授权清单见 [authorization-gates.json](evidence/authorization-gates.json)，远端授权为空。
