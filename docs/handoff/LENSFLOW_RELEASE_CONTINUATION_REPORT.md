# LensFlow 发布前续推进报告

后续状态（2026-11-24）：G1 API 与 Web 已于 11 月 23 日发布，微信当前处于正式候选包验收。最新发布基线、微信准入和接手入口见 [P0 / P1 接续交接](LENSFLOW_P0_P1_20261124.md)。

日期 2026-11-20（Asia/Shanghai）。沿用 LF-042 至 LF-045 的范围和既有源码基线。本轮推进 PostgreSQL 16.15 同版本地验收、已编译微信运行时代码检查及回退候选的离线核验。正式发布状态为 **NO_GO**。 [前次迁移报告](LF045_MIGRATION_REHEARSAL_REPORT.md)

## PostgreSQL 16.15 本地证据

从 PostgreSQL Windows 分发商 EnterpriseDB 获取便携二进制包。332,441,502 字节的 ZIP 与供应商发布的 SHA256 一致。只在本地工作区展开运行需要的目录，逐个核对原生程序的版本和哈希。 [Windows 分发说明](https://www.postgresql.org/download/windows/) · [供应商校验值](https://github.com/EnterpriseDB/edb-installers/issues/696) · [发行包回执](lf045-continuation-evidence/pg1615-archive.json) · [本地程序回执](lf045-continuation-evidence/pg1615-runtime.json)

同版复验使用独立的 Windows loopback SCRAM 实例。运行器核实进程、数据目录、端口、角色及 `server_version_num`，四个阶段分别创建独立的合成测试数据库。

| 阶段 | PostgreSQL 16.15 通过数 | 原始日志 |
| --- | ---: | --- |
| LF-042 修图确认 | 16 | [日志](lf045-continuation-evidence/pg1615-lf042.txt) |
| LF-043 统一订单 | 20 | [日志](lf045-continuation-evidence/pg1615-lf043.txt) |
| LF-044 客户短信 | 33 | [日志](lf045-continuation-evidence/pg1615-lf044.txt) |
| LF-045 合成备份恢复和迁移 | 1 | [日志](lf045-continuation-evidence/pg1615-lf045.txt) |

实际实例返回 `server_version_num=160015`。共 70 项通过，四次 pytest 启动器均退出 0。首次外层汇总把 pytest 高详细度下的导入来源注释计入 LF-043 用例标识，返回 1。按原始测试日志复核并移除该展示注释后，LF-043 的 20 个节点标识与上一轮完全一致。四次数据库清理均为 0 个剩余测试库，专用实例已停止，实例目录已移除。 [运行原始汇总](lf045-continuation-evidence/pg1615-run.txt) · [核验回执](lf045-continuation-evidence/pg1615-acceptance.json)

16.15 上再次实际执行了原生合成备份和恢复。比对了 39 张 f3 表、27 个旧序列。升级生成 6 个服务锚点，补录后为 8 个，原 UUID 按原值保留。实际观测到锁超时 SQLSTATE `55P03`，测试确认超时补录无部分写入。 [迁移实测日志](lf045-continuation-evidence/pg1615-lf045.txt)

## 微信已编译运行时代码

优先解析已编译 JavaScript，复跑统一登录、统一订单、修图审阅和私有媒体四组测试，共 131 项通过。解析记录确认测试使用了五个指定的编译后服务模块，未回退到小程序 TypeScript 运行时源码。平台请求、存储及文件操作采用测试替身。 [运行时验收日志](lf045-continuation-evidence/wechat-runtime.txt)

在隔离副本上使用已安装的本地 `wcc` 和 `wcsc`，通过 33 个 WXML 模板、组件注册和 WXSS 编译检查。默认沙箱的首次运行在启动编译器时退出，用相同哈希的二进制完成了独立复跑。 [最终编译日志](lf045-continuation-evidence/wechat-ui-compiler.txt) · [首次沙箱诊断](lf045-continuation-evidence/wechat-ui-compiler-sandbox.txt)

## 兼容回退

本地找到了历史源码归档和 g1 回退覆盖包，两个快照和源码清单经哈希核对。历史覆盖包仅改 readiness，继承历史路由和认证行为。旧 PG 14.24 用例在前向测试进程载入补丁，只实测了 readiness 条件及前向 API 读取同一个服务 UUID。当前回退门禁要求另行交付满足 LF-042 至 LF-044 的候选，并提供其实际镜像启动与业务测试证据。 [回退离线审查与验收条件](lf045-continuation-evidence/rollback-audit.md)

## 剩余正式验收

| 工作项 | 当前输入缺口 | 验收结果应包含 |
| --- | --- | --- |
| 正式迁移演练 | 经授权的生产备份副本、原 schema 与备份时间和配套媒体清单，目标运行环境与生产版本来源 | 恢复、升级及写入切换后的旧表对账，UUID 保留、锁等待、补录、失败恢复和媒体引用核对 |
| 兼容回退验收 | 单独批准并冻结的合格候选源码、对应镜像及可核验运行环境 | 镜像 ID、运行时来源绑定、g1 readiness、旧客户端必要功能、修图决定保护、身份与租户隔离 |
| 微信真机验收 | 待发布小程序包标识、获准使用的真机与受控测试身份，以及私有媒体验证所需准入 | 实际微信授权或短信到达、账号切换、修图审阅和反馈、私有预览授权与成片交付。记录包身份和设备环境并保护凭证 |

本轮生产连接、正式迁移与部署次数均为 0。

续推进测试前复核主仓 575 个及微信仓 493 个源文件的阶段哈希，非预期变化计数均为 0。 [源码一致性回执](lf045-continuation-evidence/source-invariants.json)
