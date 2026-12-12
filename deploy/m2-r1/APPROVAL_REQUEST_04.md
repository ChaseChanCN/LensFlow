# M2-R1 L3-04：已导入镜像的剩余升级步骤

PREPARED_NOT_AUTHORIZED。需要1次新的执行连接，不复用已消耗预算。

## 实际状态

L3-03已远端确认元数据差异仅为db.mounts顺序，规范化后全部值一致；新镜像已导入，Image ID为 `sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2`，Source `454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33`。随后停止旧api，在首次数据库结构摘要读取处因多行JSON解析失败停止；迁移、恢复库创建、建号和API替换均未执行。旧api重启命令成功返回，之后公网health/ready=200，匿名me=401；不将健康响应当成新Auth已上线。

已在独立本地PG16和同一新API镜像完成12项真实操作演练：原解析故障复现、修复验证、表/列/索引/约束及全表摘要、custom备份/恢复、关闭恢复库连接、应用角色执行同一迁移载荷、同一建号程序、原行和Schema保持、登录/me/注销/旧Token401。容器/网络/私密目录均按归属清理。30项续跑/权限边界测试及Ruff通过。没有重建镜像或安装依赖，没有完整S1业务栈重测。

## 固定目标及不变边界

继续 `root@8.138.5.87:22`，ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，Engine `12711407-d20e-43a0-817e-81d4f2a255e7`、Socket `/run/docker.sock`。

原Project `lensflow_s1_de6826c95049bd23`，Compose SHA `73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f`；旧3容器ID/owner、旧API image/source、DB d0均须匹配。所有镜像、归档、override、User目标及Provider关闭策略沿用此前精确审批，不变更原Compose/.env/JWT/身份Pepper/卷/PG或proxy镜像。

复用 `/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02` 中已校验的3归档及已解包文件；新备份仅写 `private-backup/l3-04`（必须不存在），旧private-backup必须为空。恢复库仍为 `lf_m2r1_restore_454afae5932b_02`，必须不存在，核对后关闭新连接并保留，不drop。不读/删失败的-01目录。

## 本次差异与明确权限

1. **1次新SSH/1次认证/1800秒，新批准起最长4小时**，新绝对UTC窗口；不自动重连，可用已提供凭据自行认证。批准后自主完成以下范围。
2. 所有主机、服务、容器、资源、端口、数据库准入仍保持。由于上轮已批准且实际执行了同一旧api的stop/start，允许该**同一容器、同一image/owner/project/NetworkID**在同一现有网段内的EndpointID/IP/MAC重新建立运行时基线；输出变化字段名，其他字段或归属变化仍停止。db/proxy网络不可放宽，CID/owner/镜像/挂载/端口/限制不可放宽。
3. 归档SHA必须保持9faa677b…、5067ae96…、6606d073…完整绑定值。已有解包文件逐成员核对大小/SHA，匹配则只读复用、不改mtime或内容；缺失成员仅从已校验归档补齐。未知路径、符号链接、已有文件不匹配均停止，不覆盖或删除。不重新load/pull镜像，只核对已导入镜像config/source/rootfs。
4. 修复psql读取为quiet模式+完整JSON解析，不改变查询授权。额外核对原表的列、索引和约束；仅将PostgreSQL恢复时确定等价的 `varchar[]→text[]` 字面量数组转换规范化比较，保留每个字面量及其余表达式，不执行约束改写SQL，不忽略实际约束变化。
5. 在新私密子目录完成真实备份和独立恢复比对；仅停止本项目api冻结写入。应用角色执行d0→e1，新增唯一 `staging-admin@lensflow.icu` 管理员、不修改/提权原账号，仅替换api；本项目proxy最多一次nginx测试/reload。
6. 复用本机L3-02的DPAPI管理员凭据，连接前本地验证密文SHA及可解密性，不重生成，不输出明文。与SSH密码不同；helper/用户名/权限语义不变。
7. 新管理员login一次，loopback和本域HTTPS me核验同一ID，logout一次，原Token两入口401；有限health和60秒资源/原服务观察。SMS/WeChat/旧合成登录/普通密码兼容关闭。成功后保留Staging运行；不部署前端、不调用真实供应商。
8. 失败按既有止损：迁移前d0未变可仅重启旧api；迁移/建号后保留e1/备份，必要时只停止新api，不回退到忽略撤销的旧验证器。不覆盖活库、不自动降级、不删除未知资源/卷。

原维护窗口20分钟、资源/日志上限、固定unit/监听保护及禁止操作沿用此前审批。其他项目、宿主MySQL/邮件/Nginx、Docker服务、CDN/DNS/安全组均不变。change-plan-04.json逐文件绑定执行源码、本地真实PG证据及前次真实结果；授权grant不在获批前创建。
