# 独立Docker与容器

本轮NOT_EXECUTED_REMOTE_FROZEN，daemon、容器与卷当前状态均未采集。额外PG16审计容器退出码/OOMKilled/退出时间为未知，不能声称已停止或清理。

预期base `/opt/lensflow-staging-s1-20261024`，binary为其下docker/docker，socket为其下docker.sock，data-root为其下data；namespace `lensflow_s1_7559cb5ce249331c`。owner须匹配 `s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886`。这些是历史预期，不是本轮观测。

未来先核实真实目录/非链接、OWNER、binary/socket和daemon身份。socket缺失只记录，不启动daemon或回退默认Docker。准确对象为namespace下db/api/proxy和 `lensflow_s1_7559cb5ce249331c-pg16-audit-01`；名字相同不足以证明归属。

只投影ID/name、imageID、状态、ExitCode/OOMKilled/RestartCount、创建/退出时间、CPU/Memory/PIDs限额、归属标签与mount来源。禁止完整inspect及Config.Env；工具拒绝原始inspect字段。三个卷pgdata/media/thumbnail_cache还需owner、Compose project、专用data-root和真实mountpoint对应。

审计容器仍运行时仅记录PG16_AUDIT_CONTAINER_RUNNING并形成独立LEVEL 2草案；不stop/kill/rm/prune/down。容器不存在也不证明测试库或数据已清理。新投影规则扩展旧归属验证器，不修改冻结规则。
