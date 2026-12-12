# LensFlow M2 三端验收

2026-11-02。本轮完成本地统一认证与客户端增量接入；外部平台真实授权、新认证上线、Web浏览器与鸿蒙设备验收尚未完成。未进行远端写操作、Docker重建、CDN/DNS/Nginx变更、生产数据迁移或Git提交/推送。

## 代码及契约

| 开发线 | 实际交付 |
|---|---|
| 主项目 | 仅client公开注册；安全SMS测试Provider/可配置限额；已有微信身份恢复；显式新近认证绑定；单JWT持久注销；原查询预算保留；受控CLI授权；隔离迁移与权限测试 |
| Web | 默认SMS/固定client注册；旧密码及双证明关联；me权威恢复；取消过时请求；注销接线；跨用户Query缓存清理 |
| 微信 | 原生微信身份/手机号入口；取消SMS自动回落；不落盘JWT/code/proof的重启恢复；退出不自动重登；M3–M5已有客户流程保留 |
| HarmonyOS | AssetStoreKit安全Token存储；me恢复核验；真实请求取消；会话切换/退出竞态；SMS契约对齐；已有原生客户流程保留 |

共享合同 `SHARED_API_CONTRACT.md` SHA256：`6fef5c0916b8daf4d840f1decc998f4ba013a7ab0eb05b5967a8d3b6b746ef70`。微信引用与鸿蒙副本实际核对一致；不能据此推断新API已在ECS发布。

## 实际执行

| 检查 | 真实结果与范围 |
|---|---|
| 后端首次全量收集 | 失败：backend单独运行未包含根scripts导入路径；日志保留，不是测试通过 |
| 后端认证回归 | 116 passed，真实隔离SQLite/FastAPI/JWT，上游受控替身 |
| 后端完整回归 | 802 passed / 7 failed / 159 skipped / 39 warnings，1031.05秒 |
| 上述7项处理后回归 | 25 passed / 0 failed：包含全部6项SQL预算用例、staging注册3种角色、新M2身份/注销/绑定/迁移测试；保留原SQL预算断言 |
| 模板时效配置 | 1 passed，真实Provider当前5分钟模板不得配超过300秒TTL，无外部发信 |
| 后端Ruff | 本轮目标文件All checks passed |
| 迁移 | 一次性SQLite升级/保留旧用户/受保护降级通过；PG仅离线生成DDL，真实PG新迁移NOT_VERIFIED |
| Web | 7文件41测试通过，TypeScript/Vite构建通过；Lint零错误、4项既有警告 |
| 微信 | 35 suites / 795 tests、TypeScript、构建、Lint通过；开发者工具SDK3.17.4、375px浅/深色及虚拟拒绝授权通过 |
| 微信客户端HTTP | 实际编译产品JS → loopback FastAPI通过：同ID恢复、单会话注销、另一会话保持、重放拒绝；wx.request为Node HTTP适配，上游微信为替身 |
| HarmonyOS | 294 passed / 0 skipped；check:m2 11/11；API24 Hvigor assembleHap成功，仅unsigned提示 |
| Harmony旧H5静态检查 | 29/31，两项历史源码/测试SHA随M2改变而失败；旧证据未改为通过，新M2校验独立保留 |
| 公网只读 | TLS证书验证、HTTPS首页/health/ready200、HTTP301→HTTPS、无Token的me/orders/preview401及私有API no-store通过 |

完整回归的6项性能失败来自增加一次独立撤销查询，已将撤销条件合并到原User查询。最后一项旧测试预期根据新的公开角色权限收紧更新，并继续验证合法client在staging仍被403拒绝。**没有再次运行完整套件，因此不称“最终全量通过”。** 159项跳过包含未配置的PostgreSQL测试，不能计入通过数量。

后端命令（backend工作目录，PYTHONPATH显式包含主项目及backend，避免namespace scripts漏导入）：

```powershell
$env:PYTHONPATH='C:\Users\Chase\Desktop\LensFlow;C:\Users\Chase\Desktop\LensFlow\backend'
python -m pytest -q --tb=short
```

最终定向命令包含以下节点，完整命令清单见 `m2-evidence/backend-commands.json`，结果见 `m2-evidence/backend-final-affected-regression.log`：

```text
tests/test_catalog_filters.py::test_sql_count_plans_and_insert_delete_ceiling
tests/test_customer_bridge.py::test_order_and_photo_sql_pagination_no_n_plus_one
tests/test_metadata_index.py::test_cursor_compatibility_identity_live_membership_and_query_bound
tests/test_metadata_overlay.py::test_keyword_combined_sql_filters_and_timeline
tests/test_photo_annotation.py::test_batch_transactions_conflicts_and_catalog
tests/test_photo_catalog.py::test_catalog_keysets_snapshot_order_and_queries
tests/test_staging_synthetic_auth.py::test_public_registration_remains_disabled
tests/test_unified_auth_m2.py
```

最终定向25项在增加独立模板测试前执行；模板追加后单独1项通过，Ruff最终重验通过。未以不同执行集合伪造一个全量通过数字。

## 隔离与清理

pytest在应用导入前指向系统临时SQLite和上传目录，后台Session/通知隔离，原development storage_local做前后SHA断言，结束清理。既有开发DB未用于create_all/drop_all或数据准备。

客户端HTTP仅用900秒期限的loopback临时FastAPI、独立SQLite/media和合成平台凭据。临时私有控制文件不是API取码接口，也未进入证据日志。服务已退出，私有控制文件、测试DB和media整个临时目录均不存在，见 `m2-evidence/integration-cleanup.json`。本轮Vite5183按归属停止，原5173保留。旧部署复验留下的两个本轮容器已在M2开始时逐项校验归属后停止、卷保留；本轮未再启动Docker工作流。

## NOT_VERIFIED 与准确阻断

- **Web真实浏览器交互**：已有Headless Edge两种启动均退出，分别Code0、Target closed；CUA及Computer Use/node_repl在初始化时报 `failed to write kernel assets ... os error 3`。尚未进行页面交互，无伪造截图，DOM测试不能替代浏览器验收。
- **Harmony模拟器/真机**：官方Emulator.exe、Pura90/API24及完整镜像实际存在。补查可用内存约2.51–3.07GiB，低于该既有4GiB设备配置；不修改设备参数、不停止其他用户应用，没有强行启动或安装。未尝试签名安装，因此不能称平台拒绝。设备AssetStore锁屏/重启、原生HTTPS仍未验证。
- **真实阿里云/微信**：未发计费短信，未进行真实wx.login/getPhoneNumber；主体资格、手机号能力与额度、供应商回执、真实账号授权仍待受控联调。Mock/Node传输替身均只计工程验证。
- **新认证ECS发布**：e1a3b5c7d989迁移、新JWT撤销及新微信接口本轮均未发布。当前公网ready200不能证明这些新能力。CodeArts报告的镜像/源码身份未通过新SSH独立核验。
- **新迁移的真实PG验证**：本轮只SQLite实测和PG离线DDL，没有把旧阶段PG成果当作本轮新迁移证据。
- **当前部署三端业务端到端**：已有预约/订单/选片/正式Delivery回归保留，但本轮没有以真实客户在ECS完成新的三端认证→全业务流程，不计为生产集成通过。

## 交付文档

- 主项目 `AUTH_SMS_M2_HANDOFF.md`、`WEB_AUTH_M2_HANDOFF.md`、`SHARED_API_CONTRACT.md`。
- 微信工作树 `C:\Users\Chase\Desktop\LensFlow-Wechat\docs\handoff\WECHAT_M2_M5_HANDOFF.md`。
- HarmonyOS独立仓库 `C:\Users\Chase\Desktop\LensFlow-HarmonyOS\docs\handoff\HARMONYOS_M2_M5_HANDOFF.md`。

后续先在独立PG验证新迁移，再准备包含供应商/主体资格、代理信任、凭据保护、回退和Token撤销保护的独立发布申请。原S1 staging禁止外部认证通道的保护仍保留，不能靠改环境名或直接翻开关绕过。本轮不自动部署。
