# LensFlow M2-R1 — Authentication Release Readiness

2026-11-02。**新版M2认证后端已实际部署到ECS Staging，并通过回环及公网HTTPS认证验收。** 本轮只升级API及授权数据库变更，没有部署前端、开启短信/微信Provider或修改其他项目。历次失败证据保留，最终结果以L3-04回执为准。

## 最终状态

| 标记 | 结论 |
|---|---|
| CODE_COMPLETE | M2功能和受限auth-m2-r1配置完成；原sealed-s1默认保护保留 |
| TEST_VERIFIED | 候选完整回归825通过、159跳过、0失败；测试前后源码与镜像一致；另有注册/建号18项、运维续跑30项和真实操作演练 |
| REAL_POSTGRES_VERIFIED | 本地PG16.15功能演练28项、同一新镜像+真实PG操作演练12项通过；ECS已实际备份恢复并迁移到e1a3b5c7d989 |
| STAGING_RELEASE_READY | 后端已通过准入、迁移、管理员登录/会话/注销及60秒观察，已投入受限Staging运行；真实Provider及客户端平台联调仍单独待办 |
| DEPLOYED | **是，仅本轮新版API/Auth配置/迁移及专属管理员**；未部署前端或生产环境 |
| PLATFORM_INTEGRATION_VERIFIED | 微信官方授权、真实SMS和Harmony设备：否；回环与公网HTTPS API认证：是，两者不能混淆 |
| NOT_VERIFIED | Web真实浏览器/390px/主题、真实SMS、微信主体/手机号资格/合法域名/官方交换、Harmony签名/设备/AssetStore真实恢复、长期负载能力、完整云端业务重跑 |

## 服务器和当前运行

- 目标：8.138.5.87；固定ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。
- 原Project：`lensflow_s1_de6826c95049bd23`，复用系统Docker Engine `12711407-d20e-43a0-817e-81d4f2a255e7`。
- 回环：`http://127.0.0.1:47115`；公网API：`https://lensflow.icu/api/v1`。
- 原Compose及.env保留；Compose SHA仍为 `73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f`。
- 生效override：`/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json`。后续维护必须使用原Compose **加此override**，不能单独执行旧Compose把API换回旧版。

| 容器 | ID前缀 | 末次程序检查 |
|---|---|---|
| API | `653ca5e1dc4f` | running / healthy，OOM=false、RestartCount=0，UID10001:10001，新镜像 |
| PostgreSQL | ee9a29a39194 | running / healthy，OOM=false、RestartCount=0，原容器及镜像保留 |
| LensFlow proxy | 8ea3ebdae164 | running / healthy，OOM=false、RestartCount=0，原容器/镜像保留，仅本容器一次nginx测试及reload |

以上状态是封存程序逐项断言后才输出最终VERIFIED事件；本地摘要不是额外一次SSH采样。60秒期间4次采样通过；末次宿主可用RAM **13.04GiB**，可用盘 **43.0GiB**。每容器CPU/RAM原始采样及完整选定字段在服务器私有 `.../m2-r1-454afae5932b-02/upgrade-result.json`，本地回执只包含通过状态及宿主空闲值，不编造未返回的CPU/RSS数字。

资源/日志限制保留并通过检查：API不高于768MiB/1CPU/96PIDs，PG不高于512MiB/0.5CPU/96PIDs，proxy不高于64MiB/0.25CPU/48PIDs，json-file日志5m×3；这些是已验证上限，不是这里重新测得的CPU利用率。原网站相关unit、MySQL/邮件/SSH及固定监听未退化；没有重启/修改这些服务，也没有新增宿主MySQL账号或重做其成功SQL健康检查。60秒观察不等于长期容量/SLA证明。

## 认证实际验收

| 场景 | 实际结果 |
|---|---|
| 新管理员密码登录 | POST /api/v1/auth/login →200 |
| 回环me | Bearer同一会话 →200，User ID 4 |
| 公网HTTPS me | 同一Bearer →200，同一User ID |
| 注销当前会话 | POST /api/v1/auth/logout →200 |
| 注销后旧Token | 回环及公网HTTPS均401 |
| 匿名me | 回环及公网均401 |
| health / ready | 回环及公网均200 |

只新增管理员 `staging-admin@lensflow.icu`，User ID **4**。旧账号未提权、改密码或合并，原有行与Schema核对通过。仅此专属管理员可使用受控密码兼容；普通密码兼容、公开密码注册及旧临时合成登录保持关闭。

管理员密码与SSH密码不同，保存在当前Windows用户的DPAPI文件：`C:/Users/Chase/AppData/Local/LensFlow/M2-R1/L3-02/admin-credential.dpapi`。用户可双击 `C:/Users/Chase/Desktop/LensFlow/scripts/show-m2-r1-admin.cmd` 在本机原生窗口查看。没有在聊天/项目文件/命令行参数/公开证据输出明文；不要把本管理员Token当客户身份塞入微信或HarmonyOS客户端。

SMS=false、WeChat=false，Mock在公网Staging被拒绝，供应商访问密钥和AppSecret未加载。不因代码已上线声称真实短信或微信官方交换已联通，不假报发信成功。

## 源码与发布身份

| 项目 | 值 |
|---|---|
| Source SHA256 | `454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33` |
| 服务器API Image ID / config digest | `sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2` |
| Desktop Image ID | `sha256:ecc27d98a18957558085e6870a359607c7bf2708d6b2251d6e258f23466a298a` |
| API tag | `lensflow-m2-auth:454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33` |
| API Docker归档SHA | `4b1c6e9dc0831ba5b1f5e321ea4005daf72b390583f82ddc9305a06e6d9574e2`，165440000字节 |
| 原API发布包SHA | `9faa677bd14ee73dccfedf9a83945c5032a11027480c9f0e8145254d9d708523`，165529600字节 |
| override SHA | `e97d32c4add43efa2b0e551238c2c5a76a6a5d4cd5587b78742183701af27197` |
| 服务器Alembic | **e1a3b5c7d989**，从d0f2a4b6c878实际升级 |

只基于既有API依赖层更新应用/迁移；未安装/升级依赖，未重建PG/Nginx。Desktop与服务器Image ID差异由镜像存储表示造成；已核对config/source/rootfs映射。原归档和镜像没有覆盖重建。

## 真实备份、恢复与回退

- 私有备份：`/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02/private-backup/l3-04/before.dump`。
- 实际大小 **133277字节**；SHA256 `6f56eebb02a2eaf7df2391329db88cdd964f1f142ef3bae820813f776527a9ee`。目录0700、文件0600；没有下载或加入公开发布包。
- 已恢复到新副本 `lf_m2r1_restore_454afae5932b_02`，核对全表摘要/行数、列、索引、约束和旧revision后才迁移活库；副本已关闭新连接并私密保留，未drop、未覆盖活库。
- 仅对PostgreSQL恢复时确定等价的字面量varchar[]→text[] CHECK表达式作验证表示规范化；保留字面量及其余表达式，不修改真实约束。其他Schema差异会阻断。
- 不重写原模型、不新建额外业务表；e1新增revoked_access_tokens及其索引，是本轮已批准迁移。
- 本次已写入注销撤销记录。**不能直接换回忽略撤销的旧API，也不能恢复旧快照覆盖活库。** 保持e1和支持撤销的验证器；故障时可只停api、保留数据，优先向前修复。downgrade有未过期撤销时会拒绝，禁止删/回填撤销绕过。
- 备份恢复到活库、全局JWT密钥轮换、删除恢复副本均需独立批准；本轮未执行。详细原操作步骤在deploy/m2-r1/UPGRADE.md，历次精确增量审批以APPROVAL_REQUEST_04.md及L3-04回执为准。

## 实际测试与证据

1. 最终候选完整回归：`python -m pytest -ra --tb=short`，**825 passed、159 skipped、39 warnings、0 failed，973.86秒，退出0**。隔离SQLite为 `C:/Users/Chase/AppData/Local/Temp/lensflow-pytest-i68kk6kd/test.sqlite`，临时目录已清理，开发storage_local指纹未变化，后台会话/上传/通知隔离。日志 `docs/handoff/m2-r1-evidence/backend-candidate-full-regression.log`，首尾Source与镜像一致。
2. 159项未计入通过：158项旧PG套件无相应启动器，1项Windows符号链接权限。39警告为既有Starlette/httpx、SQLAlchemy/Alembic、Python3.12 SQLite日期适配器弃用；未为去警告升级依赖。完整回归不是负载测试。
3. 本地PG16.15功能28项：`lf_m2r1_19fef80127124d65/result.json`，UTF8/C/C；旧身份不变、撤销跨PG重启持续、并发OTP单次消费、受限连接池、备份恢复和拒绝不安全降级。这些locale值属于本地该演练，未另行查询远端locale。
4. 新镜像smoke7项：`image-auth-smoke.json`，镜像内临时SQLite；没有把它当真实PG。
5. 外置建号及注册权限：`python -m pytest tests/test_m2_r1_admin_operator.py tests/test_registration_security.py -q -ra --tb=short`，**18通过**；R1受限配置13通过，原S1保护联合集合36通过，日志保留。
6. 原生psql/同镜像真实PG操作：`python -m scripts.m2_r1_ops.local_pg`，最终 **12项通过**，`lf_m2sql_b1cf6f4ec9686243/result.json`。一个隔离PG及一次性API容器，无宿主公开端口，不是完整S1栈或官方平台联调；合成数据，所有专属资源/私密目录已清理。先前JSON/约束表示比较/夹具CORS失败均保留，没有计为通过。
7. 运维续跑测试：`python -m pytest scripts/m2_r1_ops/tests/test_transport.py -q --tb=short`，**30通过**，`L3-03/operator-resume-tests-final-02.log`；Ruff通过 `L3-03/operator-ruff-final.log`。与完整后端825有不同范围，不机械相加为一个回归总数。
8. 远端最终权威回执：`docs/handoff/m2-r1-evidence/L3-04/execute-result.json`，SSH退出0、connectionClosed=true；备份恢复、迁移、建号、镜像身份、Auth及60秒观察均通过。L3-04授权plan SHA `5a5d564d62b662c5fafb66007e4e1934691865ff8422fb520eca220f3790ae5a`，本次1连接已消耗，不再重连。

本轮没有重跑完整云端Booking→Photo→Retouch→Rendition业务，不把认证验收当全业务重新通过；既有S1业务成果保留。没有把单元/DOM/Mock测试当作真实客户端验收。

## 失败历史与实际保护

- 只读预检发现既有可用管理员计数0；经单独确认改为受控新建一个管理员，再经各次精确写范围批准。
- L3-01上传stdin继承错误，停止并保留-01目录；未将剩余执行连接挪作重试。
- L3-02上传完成，比较未规范化顺序而在写入前停止；源文件和回执保留。
- L3-03远端确认只有db.mounts顺序不同，导入镜像后因多行JSON停止，旧api重启、公网健康复核；没有迁移或建号。
- 本地真实PG复验修复完整JSON、准确的CHECK表示比较及测试夹具CORS，再完成12项真实操作和30项续跑检查。
- L3-04新批准仅1连接，复用既有材料；允许同一旧api在已批准重启后的EndpointID重新建立运行时基线，容器/image/owner/NetworkID不变。实际仅此EndpointID及db.mounts排列变化，其他差异为空。随后全部升级验收完成。

每次停止后均未自动重连。旧H/S1或旧L3预算没有复用。没有改其他项目、宿主MySQL/邮件/Nginx、Docker服务、CDN/DNS/安全组；没有prune/删卷/未知资源清理。

## Web、微信与HarmonyOS

- Web：既有41项DOM及构建成果保留。CUA报kernel assets路径错误，最小Edge探测无DOM，因此真实浏览器登录、会话恢复、390px及主题仍NOT_VERIFIED。此次无前端部署，不能说公网Web新版已上线。
- 微信：真实AppID `wx17b8a71f38932e97`已配置，urlCheck=true，候选API为https://lensflow.icu/api/v1。类型/构建退出0，R1针对性34项通过。当前显式Mock和wechatPhoneEnabled=false；getPhoneNumber资格、合法域名控制台、服务端AppSecret和真实code交换未验证。见微信树docs/handoff/WECHAT_M2_R1_PLATFORM.md。
- HarmonyOS：ArkTS/ArkUI/NetworkKit/AssetStore实现保留，原294项测试及API24未签名HAP为既有M2证据。本轮hdc无设备、签名为空；4GiB模拟器缺宿主余量，未反复启动。当前Mock，已有TEST_CONFIG可在获准后切换；设备HTTPS、AssetStore跨进程/锁屏恢复和真实SMS仍NOT_VERIFIED。见Harmony树docs/handoff/HARMONYOS_M2_R1_DEVICE.md。
- 仅有管理员不等于有获准client测试账号；两个原生客户端仍应拒绝把管理员身份当客户。后续账号由用户指定，不擅自放行普通账号。

## 最短剩余配置/批准

1. Web：恢复可用浏览器执行环境后补真实交互验收；前端发布如需要另批，不借本次后端升级权限部署静态站点。
2. Web/Harmony真实SMS：在服务器私密配置中提供阿里云凭据，保留稳定pepper、签名/模板；单独批准受限计费试点及client测试身份后再开启Provider。默认仍关闭。
3. 微信：确认主体/手机号能力及https://lensflow.icu合法request域名，AppSecret只入服务端安全配置；另批受限Provider及获准测试身份。AppID已完成，不再要求重复提供。
4. Harmony：调试签名和真机/足够内存模拟器；再做原生网络、SMS、安全资产恢复、订单/选片/正式交付验收。不使用WebView替代。

## 本轮主要文件

R1后端配置：backend/app/core/config.py、staging.py、auth_staging.py；专项测试test_auth_staging_profile.py、test_m2_r1_admin_operator.py；本地PG驱动backend/scripts/m2_r1_postgres.py。发布：deploy/m2-r1/Dockerfile、auth.env.example、UPGRADE.md、四轮精确审批及change-plan；scripts/m2_r1_release.py、m2_r1_package.py、m2_r1_preflight.py、m2_r1_ops/*、show-m2-r1-admin.cmd。报告、归档和证据单独保存。

三个工作树的既有未提交代码保留；未reset/clean/强制checkout/commit/push，未修改首页粒子、设计系统或摄影师工作台。本轮微信仅公开AppID/校验/候选地址及R1文档，Harmony仅R1准备文档/观测证据；既有M2改动不冒称全部是R1新增。

## 可分享的部署验收附件

文件 `artifacts/m2-r1/20261102-032802-454afae5932b/m2-r1-L3-04-acceptance.tar`，SHA256 `4630d6abe2b313e69032ebca01a83162815de6e53b2d7876c642c8c23f8abfd8`，20480字节。逐成员回读验证通过，包含脱敏运行回执/状态/镜像身份；不含密码、Token、DPAPI文件或私有PG备份。原API发布包保持不变。
