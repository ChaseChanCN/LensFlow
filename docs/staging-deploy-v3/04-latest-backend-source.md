# 04 — 最新后端源码与前端契约

最新批次 **`v3-20261031-003440-pool-fix`**；Source SHA256：

```text
0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6
```

API Engine image ID / OCI manifest：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。

算法LENSFLOW_SOURCE_MANIFEST_V2，共160文件。冻结manifest为deploy/staging-v2/manifests/v3-20261031-003440-pool-fix.json，公开副本evidence/latest-source-manifest.json。本次文档复核读取160个实际文件，逐文件SHA全部匹配；不是仅复制source label。

分支design-system、Git HEAD基线02eeb17bf3e7c35be9486bf84e0d854098450e81。Git HEAD不等于含未提交内容的SourceSHA；没有reset/clean/checkout/commit/push。旧297cb95c76afb23cca55970e7afe6c8254b14a0935da8a6e46ccb1a70185fe14与历史318960均不是当前候选。

## 契约

当前唯一Alembic head为d0f2a4b6c878，共10迁移，与schema_readiness.REQUIRED_REVISION一致；07已在真实PG16读回该revision。

FastAPI main.py完整注册auth、wechat auth、bookings、customer、orders、photos、catalog、metadata/index/overlay、annotation、image edit、draft、renditions、selection、retouch、delivery、todo路由，没有只复制三个新文件。

| 当前前端 | 后端合同 |
|---|---|
| Dashboard | bookings/orders原接口；GET /renditions?state=ready |
| 订单详情/图库/分析 | order、timeline、photos/catalog、photos/{id}/analysis |
| 成品库 | 全局/订单renditions；state在SQL LIMIT前过滤，after keyset |
| 新成品缩略图 | GET /api/v1/orders/{order_id}/renditions/{rid}/thumbnail?size=512 |
| 修图与保存 | preview/export、edit-draft CAS、PhotoRendition ready/content |
| 正式交付 | 保留既有显式Delivery与MediaGrant，ready不代表已发布 |

缩略图只接受256/512，当前JWT/Order/Photo/Rendition归属链授权，真实ready文件和SHA，缓存HIT仍鉴权；私有no-store，不接受任意storage_key/路径。07实际PG HTTP证明新路由已存在并返回JPEG。

## 本轮必要修复

旧297cb本地运行暴露：上传refresh后的读事务继续占用请求Session连接，与BackgroundTasks各自Session竞争，pool2/overflow0下后续catalog失败。最新photos.upload_photo复制PhotoUploadResponse，登记分析任务后显式db.close()归还已提交连接，get_db最终close幂等。没有增加池/overflow、绕过分析或改变状态机。

新增test_upload_pool_lifecycle及照片/catalog/合成认证相关76项通过。随后以新SourceSHA重建并真实PG通过，不能把旧297cb运行补写为通过。

保留已获准的默认关闭合成密码登录：固定namespace四账号、真实数据库hash验证、JWT不晚于绝对4h窗口；带synthetic claim每次复核owner/数据库身份，关闭开关撤销；过期仅拒绝会话，不阻断核心API重启。legacy公开注册/SMS/微信/通知/CORS仍关闭。

## 回归与身份范围

最新完整backend-regression-pool-fix.log：**778 passed、1 skipped、34 warnings，675.61秒**。日志明确为隔离SQLite，不是778项真实PG测试。skip是Windows symlink权限；警告主要为已有Starlette/httpx与Alembic path_separator弃用。

Source roots覆盖backend/app、alembic/ini/pyproject、deploy/staging-v2、scripts/staging_v2；不覆盖整个仓库。前端、backend/tests和新增V3操作员脚本/Compose不假称纳入镜像SourceSHA，V3配置另记SHA。构建消费冻结context，不打包.env/演示库/客户照片/真实密钥。

证据：最新manifest、build-session-pool-fix.json、upload-pool-after-fix.log、backend-regression-pool-fix.log、synthetic-auth-validation.json。本文更新没有修改产品源码。
