# S1-Deploy-V2 — 授权与操作范围

应用Source SHA256：`318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831`。本轮结果：**REMOTE_PREFLIGHT_BLOCKED**。证据时间使用UTC存储，面向用户按Asia/Shanghai（UTC+8）展示。

当前人类明确批准：接下来30分钟、单SSH连接、五组固定只读命令，独立指纹先核验，再认证；失败停止无自动重连。真实回执绑定call_c4d8758f71d04729a8580002461329ab，见authorization-level1.json。

连接预算已消耗1/1，命令0/5；连接关闭后不再重用该批准开启第二连接。没有获得Level3；因身份/原业务/资源/回滚门禁未通过，不提交伪装为可执行的部署批准。

工具不从authorized=true或任意Shell字符串取得权限。授权级别不继承；目标、指纹、时窗、操作、目录、端口、镜像、命名空间等分开验证。远端collector无自授权CLI和密码参数。
