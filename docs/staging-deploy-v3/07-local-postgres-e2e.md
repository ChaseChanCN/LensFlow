# 07 — 最新镜像的真实本地PostgreSQL验收

最新批次 **`v3-20261031-003440-pool-fix`**；Source SHA256：

```text
0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6
```

API Engine image ID / OCI manifest：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。

本文件由原待执行合同更新为实际记录。最新运行批次v3-20261031-pool-fix-local-01，公开结果artifacts/staging-deploy-v3/v3-20261031-pool-fix-local-01/result.json，状态 **VERIFIED_LOCAL_POSTGRES_V3_E2E / VERIFIED_V3_LOCAL_BOUNDED_E2E**。

这是本机Docker中真实PostgreSQL16、最新FastAPI镜像和Nginx的HTTP/JPEG业务，不是SQLite测试，也不是ECS部署。remoteUsed=false，不能写SERVER_STAGING_E2E_VERIFIED。

## 隔离与真实数据库

| 项目 | 实测 |
|---|---|
| namespace | lensflow_s1_0411592758e19434 |
| DB / current_user / owner | lensflow_s1_0411592758e19434_app，三者一致 |
| owner comment | 本轮marker核对成功 |
| encoding / collation / ctype | UTF8 / C / C |
| Alembic revision | d0f2a4b6c878 |
| 本轮查询到的DB OID | 16385，来自当前查询，不复用历史常量 |
| 库会话计数 | 初始2、最终3；max_connections20 |
| Nginx监听 | 127.0.0.1:55917 |
| Compose SHA | f6bb3046cb05e285c76af11fde7a4499ba75f41cb217af2e8b4b7e9b78f7d1ef |

activeDatabaseConnections是结果字段名，实际SQL计数该库全部pg_stat_activity会话，可能含idle，不能说均在active。独立role/database、三卷/两网络，不复用原演示/生产/旧S1卷，不暴露5432/API端口。顺序为PG健康→新空库/owner检查→migration→API→Nginx，migrationBeforeAPI=true。

V3适配在scripts/staging_deploy_v3与deploy/staging-v3/compose.local.yml，单独记录SHA，不假称纳入旧V2镜像SourceSHA。

## 实际HTTP与像素验收

公开httpObservations有80项记录；并发段另行记录状态，不将80当完整网络总量。

| 分段 | 真实结果 |
|---|---|
| Smoke | health/ready200，四固定账号真实POST /auth/login及auth/me；无认证/无效token401 |
| JPEG | 两张640×360受控合成JPEG经真实上传、catalog、asset、原图thumbnail和analysis读取 |
| 草稿 | GET/PUT edit-draft成功，旧revision409 |
| 像素 | 非零参数与基图确有像素变化，真实JPEG preview/export成功 |
| 平台成品 | POST202后有限轮询ready，metadata/content与SHA正确 |
| 新成品缩略图 | 真实512×288 JPEG，随后缓存HIT；私有no-store/Content-Type/nosniff校验 |
| 筛选 | 全局/订单ready、failed空态、非法state422，保留keyset合同 |
| 权限 | 暖缓存后未认证401、客户403、其他摄影师403、错订单404、非法size/query/state422；越权catalog/draft/content/Delivery拒绝 |
| Delivery/MediaGrant | 仅本地准确允许的合成链实际创建Delivery及私有下载，跨用户拒绝；未向真实客户发布/通知 |

输入是受控合成JPEG，不称为真实客户作品；真实后端处理和文件存储没有用CSS或静态响应替代。成品、预览、导出是同参数真实像素结果。

成品缩略图512×288、26,373bytes，SHA `c60033467be8003a88b6e313d9736411350ac3f44ec6dace300961210a6d3d76`。全尺寸成品640×360、36,052bytes，SHA `0c0ff18dee06f590a6c3d94a470396ddd5415cd340065f915b3b7cfc2c110601`，与同参数preview/export一致。

## 原图与秘密保护

V3不是靠旧workflow固定sourceSHAEqual=True证明原图不变：它从真实PG Photo经Storage.open_read读取私有文件，上传内存SHA与首次读回比对；处理前后两原图字节数和SHA逐一相同，originalSHAUnchanged=true。

| photo_id | bytes | before/after相同SHA256 |
|---|---:|---|
| 1 | 19,766 | `4f617d6f6185be7598240c73f7e114a4161ea267dd24f7c22670a41084748172` |
| 2 | 19,731 | `f281efe25facc4e5933e9f7c8d2167c2c15235eb30ed3d72de34eceb5bffc9f8` |

公开证据tokensPersisted=false，不保存密码、JWT、headers、登录响应body或storage_key。Docker运行本身需要env凭据，不能声称容器内没有secret。本次文档任务未读取runtime-private.json。

## 有界资源与429

仅230,400像素小图、最多2并发，初始200/429，实测1次429，退避后单路恢复200。一个render槽未变，没有提高worker/取消限流或在生产压测。该结果不等于峰值容量验证。

| 服务 | memory / swap总上限 | CPU | PID | UID | 结束时状态 |
|---|---:|---:|---:|---|---|
| API | 768 / 768MiB | 1.0 | 96 | 10001:10001 | healthy、restart0、OOMfalse |
| PG16 | 512 / 512MiB | 0.5 | 96 | 70:70 | healthy、restart0、OOMfalse |
| Nginx | 64 / 64MiB | 0.25 | 48 | 10001:10001 | healthy、restart0、OOMfalse |
| migrate | 768 / 768MiB | 1.0 | 96 | 10001:10001 | 先于API完成 |

稳态上限1344MiB，单worker、pool_size2/max_overflow0、PG max_connections20。最终stats快照API104.6MiB、PG66.2MiB、proxy3.773MiB，不是实际峰值。只读根、drop ALL、no-new-privileges、有界tmpfs和日志轮转、unless-stopped均经配置/容器检查；没有重启宿主，不能宣称ECS开机恢复已实测。

## 旧失败与本次修复

旧297cb候选的local-01/02/03均DEPLOYMENT_PARTIAL，原因依次BUILD_BLOCKED_RESOURCES、IMAGE_INSPECT_FAILED、HTTP_EXPECTATION_FAILED。它的构建导出成功不能覆盖业务失败。

第三次运行经只读诊断发现上传请求refresh后的读事务仍占pool连接，与BackgroundTasks冲突。修复为复制响应后close请求Session，不扩大连接池；定向76项通过，重新快照/构建为本页新SourceSHA之后，才获得本份真实PG业务通过记录。旧失败证据不删除、不改写。

最新全量后端回归另为隔离SQLite：**778 passed、1 skipped、34 warnings、675.61秒**。Windows symlink权限导致唯一skip；主要warning为已有Starlette/httpx与Alembic配置弃用。它不是778项真实PG测试。本次只读核对日志，没有重新运行测试。

## 合成窗口与保留范围

四固定合成账号经受控seed后真实HTTP密码登录，不注入前端store，不直接签JWT假装登录。legacy公开注册/SMS/微信/通知/CORS关闭。公开scope窗口到期2026-10-30T20:26:27.035819+00:00（北京时间31日04:26），不自动续期；到期拒绝合成会话，但不阻断核心API重启。

keptRunning=true只表示批次结束时准确归属容器被保留供浏览器对接，不保证阅读时仍运行或窗口有效。后续停止需local_runtime stop校验project/owner/source/generation，不按端口误停，不删卷。本报告更新没有连接/启动/停止容器。

## 可报告状态

VERIFIED_LOCAL_POSTGRES_E2E及最新本地镜像、新缩略图HTTP验收成立。浏览器E2E另看前端联调证据，不能用后端HTTP冒充。远端load/迁移/API/Nginx、服务器成品验收、原业务前后保护、整机恢复未由本份结果证明；02/03仍有门禁，批准/远端结果由08以后单独记录。

证据：本批result.json、commands.json、migration/容器检查及final-stats.json；backend-regression-pool-fix.log、upload-pool-after-fix.log。


## 后续本地重启持久化复核

只读核对追加证据artifacts/staging-deploy-v3/local-restart-01/result.json：状态VERIFIED_LOCAL_OWNED_CONTAINER_RESTART_PERSISTENCE，按准确owner分别重启PG、API、proxy后，三订单ID、photo1草稿0.7EV/revision2、V1/V2两份成品bytes/SHA及两份原图bytes/SHA逐一保持。三服务恢复healthy，OOM=false、RestartCount=0；未重启宿主、未删除卷、未使用远端。

恢复后单点内存PG21.57MiB、API93.89MiB、proxy3.238MiB，与前述业务结束时stats属于不同时间点，均不是峰值。该结果证明本地数据/媒体跨容器重启保留，不能代替异常退出自动恢复、宿主重启或服务器验证。浏览器的页面加载中间态与完整恢复证据仍应在14的独立联调记录中区分。
