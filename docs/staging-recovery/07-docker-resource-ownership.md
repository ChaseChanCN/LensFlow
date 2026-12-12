# 独立Docker资源归属

当前远端归属未复核；以下只是冻结记录中的预期值。

| 项目 | 必须核对的值 |
|---|---|
| base | `/opt/lensflow-staging-s1-20261024`，不得为链接 |
| 目录OWNER内容 | `SYNTHETIC_S1_EXCLUSIVE_20261024` |
| 客户端binary | `/opt/lensflow-staging-s1-20261024/docker/docker` |
| socket | `unix:///opt/lensflow-staging-s1-20261024/docker.sock` |
| Compose namespace | `lensflow_s1_7559cb5ce249331c` |
| owner label | `s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886` |
| 常驻容器 | 上述namespace加 `-db-1`、`-api-1`、`-proxy-1` |
| 额外审计容器 | `lensflow_s1_7559cb5ce249331c-pg16-audit-01` |
| 命名卷 | namespace加 `_pgdata`、`_media`、`_thumbnail_cache` |

先确认目录、文件类型、OWNER、binary与socket属于该独立daemon，再使用该binary和 `-H` 专用socket检查准确容器。socket不存在或daemon未运行则记录，不启动、不回退默认daemon。名字吻合不足以证明归属，owner/project标签、挂载来源及路径也须吻合。审计容器不一定有Compose project标签，不能伪造为已观测；namespace与其准确name/owner分别核对。

只读检查仅输出容器名称、ID、创建时间、State.Status/ExitCode/OOMKilled、RestartCount、资源限制、owner/project/source标签及卷来源。禁止完整 `docker inspect` 导出，因为其中Config.Env可能含凭据。日志路径只作归属验证，不直接复制原日志。允许的静态日志为独占目录内daemon.log、pg16-audit.log、pg16-audit.exit、build-release9.log，最大100条/64KiB/5秒，先投影脱敏；不递归搜索日志。

卷需同时核对标签和专用data-root下真实mountpoint，不接受只凭卷名。`validate_resource_identity.py` 对供应的三卷、数据库OID/owner/marker/revision等作离线核对；通过只标记 `VERIFIED_LOCAL_IDENTITY_INPUT`，不能代替实际远端采集和数据库完整性检查。

LEVEL 1 不执行stop/kill/rm/prune/compose down/volume rm/daemon restart。即使额外测试容器仍运行，也先记录状态与有限资源信息。停止建议必须单独列明准确容器ID/name/owner、风险、日志保全、数据/备份影响及回滚，申请LEVEL 2。旧17号文档曾描述可停止的条件；本轮S1-R的独立授权要求优先，不构成现时停止授权。
