# 定点诊断待执行说明

状态：**PREPARED_NOT_AUTHORIZED_NOT_CONNECTED**。上次预检预算已经消耗，不能再运行旧CMD。本说明不是连接批准。

固定程序：`scripts/staging_deploy_v3/diagnostic_program.py::PROGRAM`。执行目标和完整范围见同目录 `diagnostic-scope.md`；连接获批后应由root的新session执行器将这个实际字符串直接base64送给远端Python，不能上传到远端文件或改写程序内容。

新执行器为 `scripts/staging_deploy_v3/native_diagnostic.py`，独立OUT固定为 `docs/staging-deploy-v3/evidence/service-diagnostics-01`。使用新的format、当前人工答复引用、绝对UTC窗口、程序/执行器/范围/原生SSH/手动CMD/纯参数helper及公钥pin SHA；create-only地先消耗1次预算。客户端120秒、远端90秒、一次native密码输入，无自动重连。stdout唯一结果框架为 `LENSFLOW_V3_DIAGNOSTIC `，JSON内scope固定 `S1_DEPLOY_V3_SERVICE_DIAGNOSTIC` 且nonce必须与本次随机nonce相同。不得把仅验证握手成功等同于TLS/MySQL功能通过。

密码只由用户手工打开的 `scripts/staging_deploy_v3/run-approved-diagnostic.cmd` 中原生ssh处理，不进入Python参数/环境/文件或聊天。CMD校验新grant及新批准引用文件存在后调用新执行器；不插入文件内容到shell命令，不用set/p读取密码，也不复用旧CMD。

## 准备与授权记录

root审阅完成后可进行纯本机准备（不连接、不自动授权）：

```powershell
.agentwork/design-system/p5-venv/Scripts/python.exe -m scripts.staging_deploy_v3.native_diagnostic prepare
```

prepare仅调用本机ssh-keygen读取现有公开known_hosts，核对批准ED25519；生成create-only的 `diagnostic-plan.json` 与 `diagnostic-approved.known_hosts`。不会创建grant、批准引用或连接预算。准备后不要修改固定程序、执行器、范围、CMD或旧纯参数helper，否则SHA校验拒绝。

必须在新用户准确批准后，由root在该OUT创建 `diagnostic-grant.json`，包含且仅包含以下字段（不要把占位值原样写成真实授权）：

```json
{
  "format": "LENSFLOW_V3_SERVICE_DIAGNOSTIC_GRANT",
  "humanReference": "本轮新的用户批准引用，禁止复用旧预检引用",
  "issuedAt": "实际UTC时间，必须不早于本次plan.preparedAt",
  "expiresAt": "绝对UTC截止，执行时剩余120秒至1小时",
  "planSHA256": "diagnostic-plan.json原始字节SHA256",
  "programSHA256": "plan中的programSHA256",
  "wrapperSHA256": "plan中的wrapperSHA256",
  "maxConnections": 1,
  "connectionsUsed": 0,
  "maxRemotePrograms": 1,
  "maxPasswordPrompts": 1,
  "remoteDeploymentAuthorized": false,
  "oldPreflightReused": false
}
```

另建UTF-8无BOM的 `diagnostic-human-reference.txt`，仅一行，内容必须与grant.humanReference相同；引用字符只允许英文字母、数字、`:/_.-`，10–256字符。该文件是批准引用，不含密码/JWT。缺grant、缺引用、引用不符、过期、SHA变化或预算已消耗都拒绝连接。

本机手工CMD固定调用如下；不要在Agent中自动打开Terminal绕过策略：

```powershell
python.exe -m scripts.staging_deploy_v3.native_diagnostic execute --grant "docs/staging-deploy-v3/evidence/service-diagnostics-01/diagnostic-grant.json" --human-reference-file "docs/staging-deploy-v3/evidence/service-diagnostics-01/diagnostic-human-reference.txt"
```

也支持root审阅后的 `--human-reference "本轮新的引用"`，与引用文件参数互斥。执行入口必须Windows且stdin为交互TTY；预算文件原子create，两个窗口也不能消耗两次。只有原生SSH直接读取用户密码，禁AskPass、代理、私钥和转发。只对自己创建的SSH PID施加120秒超时，不停止其他进程。

新执行器只复用旧 `native_preflight.native_arguments` 纯参数构造及公钥fingerprint计算，不调用旧authorize/prepare/execute，不更改旧模块状态。新grant、OUT、范围和预算完全独立。结果经过新scope/nonce/字段白名单、JWT/PEM检测及控制字段验证；原始stdout噪声、stderr和凭据不会写入结果。

后续执行结果应分别判断：

- `tls.checks[*].category`：VERIFIED才表示严格链和主机名验证成功；证书过期、未信任issuer、hostname mismatch等保持真实失败类别。
- `configuredPublicCertificates`：只是现有配置公有文件投影，不证明当前Nginx已经加载该文件，不替代失败的TLS结果。
- `mysql.status`：仅 `VERIFIED_READONLY_SELECT` 表示真实无凭据socket查询成功；queryAttempts可为0或1，不对认证拒绝进行第二次连接。
- `disk.resizeCommandsExecuted=false` 与 `tools[*].executed=false`：仅证明工具存在性，不能标为扩盘已完成。

该诊断不会修复证书、扩盘或安装Docker；任何后续有状态动作必须进入精确部署/维护批准范围。
