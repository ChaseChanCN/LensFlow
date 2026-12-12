# M2-R1 L3-03 数据库摘要停止与真实操作复验

计划SHA b133a6c4432cd02912ec14b7282cf3aad623aa73875c02021e5ef37eddda7b37，批准call_94d40d3a21264d05ada6d9fc939af414。连接已消耗并关闭。

实际远端事件：db.mounts仅顺序差异，规范化差异为空；新镜像成功导入并核对Image ID cb38a7e9…/Source454afae5…；旧api已停止；随后结构摘要JSONDecodeError，migrationAttempted/adminCreated/revocationWritten/apiReplaced均false；旧api重启命令返回成功。另做公网只读health/ready200、匿名me401，不增加SSH，不冒称新API部署成功。

原解析器只取以“{”开头的第一行，但原生psql的嵌套JSON聚合可能换行。已在独立PG16实际复现，改为psql quiet和完整JSON解析。首次本地恢复比较又发现PostgreSQL把varchar[]转text[]的CHECK表达式重解析为逐元素转换，数据并未改变；现在只规范化这一种确定的字面量数组等价形式，列/索引/其他约束仍精确核对。另一次本地夹具缺少CORS_ORIGINS，被原Staging保护拒绝；修正夹具为空CORS，没有放宽生产保护。

最新真实复验 `m2-r1-evidence/lf_m2sql_b1cf6f4ec9686243/result.json`：12项通过；单个本地PG+一次性API工具容器，非完整S1栈，无远端和真实客户数据。覆盖同一快照/备份恢复/关闭恢复库/迁移payload/helper建号/原数据Schema保持，以及新镜像+真实PG的登录、me、注销、旧Token401。容器、网络和私密目录清理已核对。原28项真实PG功能演练、825完整回归及镜像身份仍保留，各类证明不混为一谈。

所有失败日志、合成Schema差异以及失败源文件保留：L3-03/frozen-source组合SHA与连接记账匹配；新续跑单测30通过，涵盖未知文件保留、同字节成员幂等复用、实际变更拒绝、完整JSON读取、CHECK规范化边界及已批准旧API重启的运行时网络边界。

后续L3-04只需一个新连接，复用已上传/解包/导入的材料，在新的私密备份子目录继续；原Compose、DB d0和现有账号均未迁移或变更。没有在旧授权下继续重连。
