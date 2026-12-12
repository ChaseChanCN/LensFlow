# 原服务健康优先：当前执行状态

用户已选择“先查清原服务健康”，未接受既有基线限制。LensFlow远端上传、Engine安装/启动、PG迁移、API及Nginx部署继续暂停。两次已批准的只读SSH均已执行、关闭且消耗预算，不可重用。

## 已取得的事实

详见[定点诊断结果](service-diagnostic-findings.md)：最新根盘可用44.64GiB；三个配置候选域名在回环443收到同一名称不匹配且日期已过期的leaf；MySQL socket认证层回应1045，但成功SQL及服务端版本仍未验证。这不是三个公网网站全部故障或MySQL宕机的证明。

## 本地准备已完成

新增 `scripts/staging_deploy_v3/nginx_config.py`，仅纯解析，无网络/进程/文件探测。沿显式include链保持HTTP/stream上下文、拒绝循环和动态include、保留引号与空字符串语义；投影只含HTTP server_name/listen和公有ssl_certificate引用，不导出私钥、密码或proxy_pass。13项本地测试通过，Ruff通过。没有把磁盘上的配置称为运行worker已加载配置。

下一实际核查应先识别当前Nginx master与其主配置/prefix，再追踪真实include链。原配置候选目录扫描不再充当活动HTTPS站点清单。主配置及公有文件必须限定真实路径、所有者、大小/数量/深度，原文与密钥路径不得进入证据。若磁盘文件比worker/reload时间更新，必须标记运行配置仍不确定。

如需查询编译默认路径，可只采用受信现有Nginx的 `-V`，投影conf-path/prefix；不能用 `-t`/`-T`。官方说明后两者会尝试打开配置引用文件，可能接触私钥，超出本轮只读投影意图。[Nginx命令行文档](https://nginx.org/en/docs/switches.html)

## 目前缺少的输入

**后续更新**：用户已确认lensflow.icu及CDN HTTPS，其他域名都是其他项目且禁止修改；MySQL账号忘记并提出新建。实际代码无MySQL依赖，现有管理员认证缺失使共享MySQL新建请求无法执行。当前详细状态与待确认决策转见[20](20-project-boundary-and-database-clarification.md)，下面保留此前核查准备背景，不再表示仍等待域名说明。

1. 用户确认必须保护的活动网站域名，以及HTTPS实际由此ECS直接提供还是已有CDN/其他终止入口。无需完整配置或私钥。
2. 一个现存、可用于本机socket健康检查的MySQL账号用户名。仅提供用户名，密码不得进入聊天；不创建账号，不改变权限，不读取凭据文件。检查只执行 `SELECT 1, VERSION()`，不读业务表。

已通过异步问题集中请求以上两项非敏感信息。收到后才能冻结准确的探测域名、入口及SQL身份，完成下一轮受限程序与授权范围。现有诊断执行器使用 `-T`，不能直接拿来承载MySQL密码交互；原生交互方案须先在隔离环境验证不回显、不落盘、不将秘密写入参数/环境/证据，完成后再申请新的准确一次连接。当前尚未创建新grant或第三次连接。

## 已结束的本地联调服务

本轮临时5191 Vite与随机namespace `lensflow_s1_0411592758e19434` 的PG/API/代理在验证完成后已按准确归属停止；卷和证据保留，未删除数据。`local-restart-01`保留实际重启恢复成功记录；`local-stop-01`保留停止证据。原5176/8059等演示服务未操作。

这些是部署工具的局部新增，不改变最新backend source/image身份，不修改首页粒子、设计系统或客户端代码。尚不具备 `VERIFIED_EXISTING_SERVICES` 或 `SERVER_STAGING_E2E_VERIFIED`。
