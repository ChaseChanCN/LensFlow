# V3 只读预检工具调用

实现只生成了新工具与安全测试。本文件不授予连接权限；root必须先复核固定程序，并引用本轮真实用户批准。没有执行SSH连接。

## 1. 本地准备，无网络

主项目目录执行：

```powershell
.agentwork/design-system/p5-venv/Scripts/python.exe -m scripts.staging_deploy_v3.native_preflight prepare
```

生成 `docs/staging-deploy-v3/evidence/preflight-plan.json` 和同目录的公开主机pin。prepare仅调用本机ssh-keygen查询用户现存known_hosts；不会请求或读取密码、私钥，也不会联网。create-only：已有plan时拒绝覆盖。

固定直连显式使用 `-F none`，避免代理、Match命令、agent或私钥路径；不修改用户SSH配置。只接受已批准ED25519公钥，StrictHostKeyChecking开启，password-only且最多一次输入。

## 2. root记录真实批准

在新建 `preflight-grant.json` 中记录以下**全部且仅以下**字段：

```json
{
  "format": "LENSFLOW_V3_READONLY_GRANT",
  "humanReference": "current-chat:user-reply:call_2cc0bc65109445349540d7689bda1a22:question0",
  "issuedAt": "本次实际UTC时间，带时区",
  "expiresAt": "绝对UTC截止，剩余180秒至1小时",
  "planSHA256": "preflight-plan.json原始字节SHA256",
  "programSHA256": "plan中的programSHA256",
  "wrapperSHA256": "plan中的wrapperSHA256",
  "maxConnections": 1,
  "connectionsUsed": 0,
  "maxRemotePrograms": 1,
  "maxPasswordPrompts": 1,
  "remoteDeploymentAuthorized": false
}
```

用户真实答复为“批准本轮只读预检”。不得把占位字段原样当有效授权，不使用旧S1授权，不添加authorized=true或任意命令字段。prepare后修改程序/wrapper/scope文档会改变SHA并被拒绝；应先完成代码审查后prepare。

## 3. 仅在可见的本机独立交互控制台执行

```powershell
python.exe -m scripts.staging_deploy_v3.native_preflight execute --grant "C:\Users\Chase\Desktop\LensFlow\docs\staging-deploy-v3\evidence\preflight-grant.json" --human-reference "current-chat:user-reply:call_2cc0bc65109445349540d7689bda1a22:question0"
```

WorkingDirectory必须为主项目。需要由Windows启动一个可见的独立console，以便用户直接向原生ssh输入一次密码，输入不回显。wrapper使用继承stdin，不调用input/getpass、不读取或存储密码；日志只保存结构化握手事件和固定程序结果。

execute必须Windows且stdin为TTY。先以原子create写入preflight-connection-start.json消耗预算，然后最多启动一个SSH进程；失败也不自动重试。总限时180秒，远端alarm120秒。只会终止自己启动的SSH PID。预检结果保存在preflight-result.json；stderr原文和mail banner不持久化。

## 4. 真实功能与未验证边界

主机身份与资源、固定unit状态、监听元数据；默认Docker与历史S1 socket只读GET投影；仅旧S1和新V3目录元数据；最多3个现有Nginx具体主机名回环HEAD；一次禁配置/禁login-path的MySQL SELECT1尝试；25/143无认证greeting；journal仅PRIORITY计数。不会改配置、操作daemon/容器、读取邮件或业务表。原服务非零查询不自动等价于服务损坏，支持保留systemctl部分有效结果。MySQL失败只记录queryAttempts=1及NOT_VERIFIED。

本机纯测试对固定程序做AST分析/仅提取单个纯helper，未在Windows运行Linux入口，也没有网络fixture。第一次测试因指定basetemp父目录不存在出现5通过27环境错误，创建主项目内父目录后重新执行34项全部通过；没有删除或跳过失败用例。
