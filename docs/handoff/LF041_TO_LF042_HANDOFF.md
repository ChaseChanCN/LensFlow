# LF-041 → LF-042 修图版本确认安全修复交接

状态：**具备开始评审/设计的条件；未获本文件以外的实施授权**。本轮LF-041仅读源码，不修复。当前canonical含正式任务原文到达前的提前CAS补丁，必须先复核而非假定从零开始。

## 1. 精确入口和当前事实

主项目 `backend/app/main.py` 挂载retouch router于 `/api/v1`；旧路径 `POST /api/v1/orders/{order_id}/confirm-retouch`，当前函数 `backend/app/api/v1/retouch.py:307`。

当前canonical调用链：

```text
POST confirm-retouch
  -> require_role(client)
     -> get_current_user: JWT解码、撤销、可信来源、scope路由、管理员隔离
  -> order_access(owner/tenant)
  -> 缺请求body:409，不改业务
  -> RetouchConfirmationRequest.expected_versions
  -> customer_retouch.ReviewDecision(action=confirm)
  -> decide_review
     -> lock_user(customer)
     -> order_access(lock=True, populate_existing)
     -> review_snapshot(tasks + latest published versions)
     -> 完整集合和WAITING_CLIENT_CONFIRM检查
     -> tasks confirmed + OrderStateMachine -> WAITING_DELIVERY
     -> OrderTimeline(confirm_retouch)
     -> 同事务commit
  -> 兼容返回首个RetouchTask
```

新路径 `GET/POST /api/v1/customer/orders/{order_id}/retouch-review`：从customer router包含nested router；customer principal白名单需要识别nested模板，但同时匹配实际完整路径，不允许任意前缀。

微信原始backend的旧确认函数仍是无body：order_access(lock=True)→若RETOUCHING则代摄影师推进WAITING_CLIENT_CONFIRM→OrderStateMachine推进WAITING_DELIVERY→全部task confirmed→commit；完全没有客户所见版本集合。两棵代码的事实不能混成一个结论。

## 2. 已发现的同域侧入口：不能只修一个URL

**P0：**主项目 `backend/app/api/v1/orders.py:54` 的PATCH status仅拦client→WAITING_RETOUCH，未拦client→WAITING_DELIVERY。`order_state.py:69`邻近的WAITING_CLIENT_CONFIRM分支允许client执行该转换。普通、未限customer scope的客户JWT只要拥有该订单，就可经过通用状态接口绕过版本集合。customer-scoped token另被白名单拦住，但旧普通客户JWT仍需处理。LF-041未发请求复现，属于已确认源码链及待运行负向断言。

**P1：**`retouch.py:169`旧feedback选服务器最新version，未要求expected版本；`retouch.py:226`task/status允许客户confirmed/rejected，缺少具体version和全面阶段约束，甚至可以在后续交付阶段改task。LF-042应列出全部客户“同意/拒绝/反馈/阶段推进”入口，避免保留绕行。

摄影师侧 `upload_retouch_version`持有订单锁并验证WAITING_RETOUCH/RETOUCHING/WAITING_CLIENT_CONFIRM，保留canonical require_photographer_capability。不能用微信原始函数覆盖它，否则会丢摄影能力边界。

## 3. 模型与具体读写字段

| 模型 | 读取 | 写入 |
|---|---|---|
| Order | id/client_id/company_id/photographer_id/status | 合法目标status |
| RetouchTask | id/order_id/photo_id/status | confirmed或反馈目标task rejected |
| RetouchVersion | id/retouch_task_id/version_no/uploaded_at/storage_key | 确认不创建/修改版本；上传新建版本 |
| RetouchFeedback | 决策所审task/version | author_id/content/version_id |
| OrderTimeline | 已有记录用于断言唯一业务转换 | actor_id/from/to/action |
| User/PhoneIdentity/会员 | 身份可信及资源归属 | 不提权、不改手机号/角色/来源 |

latest按version_no desc、id desc，集合按task_id/version_id排序比较；最多100个task，超过范围409并要求人工处理。当前task/版本不是数据库FK完备模型，不能因此省掉资源与版本所属校验。

## 4. 认证、事务和锁约束

保留主项目deps、security、not_revoked_predicate及customer_routes；不能移植微信旧deps。普通client和CustomerPrincipal都要覆盖，admin客户投影只在已有准确source/ID/可信phone/微信关系下成立，不能为测试新增管理员例外。

写入使用同一customer行与order行序列化边界；版本上传与客户决定争用同一order锁。需要PG16.15双会话验证真实阻塞顺序；SQLite单进程通过不足以证明PG锁。任何失败必须rollback任务状态/反馈/时间线/订单，避免部分提交。

当前新版decide_review可复用完整版本集合、阶段检查、同事务反馈及状态机。复用应整理为共享决策服务或等价单一权威实现，避免长期让API模块直接调用另一路由函数导致未来依赖漂移；是否重构取决LF-042明确范围，不能借机重写订单域。

## 5. 推荐契约

读：`GET /customer/orders/{order_id}/retouch-review`返回order_id/status/editable和当前published版本列表（task_id、version_id、version_no、uploaded_at、status、preview_available），不返回storage_key。

确认：

```json
{"action":"confirm","expected_versions":[{"task_id":12,"version_id":31}]}
```

反馈：

```json
{"action":"feedback","task_id":12,"content":"请保留肤色","expected_versions":[{"task_id":12,"version_id":31}]}
```

数组必须覆盖全部可确认task，不重复、严格正整数、版本必须属于task且为当前版本。status由服务器状态机决定，不能由body指定。不匹配或阶段变化409；非法字段/空白反馈422；身份/归属按canonical401/403/404边界，不泄露其他租户详情。重复成功请求至少应安全拒绝409，不重复时间线；若未来做幂等回执，需要另定准确请求身份，不能默默重新确认新版本。

旧confirm-retouch可保留URL与原成功响应结构，但要求expected_versions。旧无body请求安全409并给可理解升级提示；严禁服务器代填最新版本。普通status及旧task/status等不得绕过同一决定。只有明确客户端已读取并审阅的版本集合才可确认。

## 6. 客户端调用位置与兼容

- 最新微信：`miniprogram/services/retouch-runtime.ts:29/40/45`读取、重读、提交review；`pages/order-detail/order-detail.ts:34`进入审阅；先成功载入每个预览才允许客户端决定，网络未知后必须重读，服务端仍独立CAS。
- Web：`frontend/src/api/retouch.ts:77`的confirmAllRetouch现在是前置补丁后的必需expectedVersions参数；搜索未发现当前产品页面直接调用。RetouchPage以B端为主，不能据此推出任何旧外部调用不存在。
- 已发布旧微信包：NOT_VERIFIED。现有旧报告有开发预览，并无当前正式发布包/版本摘要。应在后续确认旧包身份后定位真实调用，不编造“旧微信就在某行调用confirm-retouch”。
- 历史无body调用在主仓测试helper及微信严格XFAIL中确实存在，具体字段和路径可作为兼容风险证据，但测试不是已发布客户端。

API先发时旧预约/订单/选片/交付保持原数字ID及响应形态，新service UUID并存。旧不安全确认安全失败可能改变体验，需明确提示/升级策略；不得放开无版本旧逻辑来追求表面兼容。

## 7. 必须覆盖的测试设计（本次未执行）

1. 空body、空集合、重复task、布尔/负数ID、跨task版本、额外字段、超100项严格拒绝且零业务写入。
2. 旧版本、缺task、新增task、未发布/无版本task、已取消/待修/已交付订单不能确认。
3. 正确完整版本集合仅产生一次状态转换和时间线；确认重放不再次写入。
4. 普通client JWT与customer scope两套身份：本人可操作，外客户/跨公司/摄影师/平台admin按原边界拒绝；撤销/不可信phone立即失效。
5. **PATCH order/status目标WAITING_DELIVERY的旁路负向测试**；旧feedback/task status不能绕过版本化或终态保护。
6. PG双会话confirm/confirm、confirm/feedback、feedback/feedback只有一个决定提交。
7. 上传先赢→旧版本确认409；确认先赢→晚上传拒绝；事务失败时所有task/feedback/timeline/order回滚。
8. 新版本、反馈或确认后旧MediaGrant失效；过期授权拒绝；retouch禁止download。
9. 旧URL成功响应兼容；无body升级提示；Web类型/构建及最新微信未知结果重读/账户切换/重复点击保持。

现有可复用位置：主项目 `tests/test_customer_retouch_review.py`；微信 `tests/postgres/test_retouch_review.py`包含并发决策、publication_wins、confirmation_wins及事务回滚用例；客户端 `tests/unit/retouch-review.test.ts`。这些测试的provider与数据作用域需保持隔离。禁止为用例通过删除真实权限边界。

## 8. 严格XFAIL交接

路径：`C:/Users/Chase/Desktop/LensFlow-Wechat/backend/tests/postgres/test_retouch_cloud_scope.py`。

名称：`test_retouch_cloud_scope_legacy_unversioned_confirmation_is_denied`。

装饰：`pytest.mark.xfail(strict=True, reason="Legacy confirm-retouch lacks version CAS; unresolved release blocker")`。

断言：普通客户headers调用旧POST无body，期待409。微信原始源码仍会接受；canonical提前补丁已拒绝。LF-042需要在明确canonical测试环境把该缺口转为普通安全回归，并补旁路，不能把原XFAIL的旧报告当当前绿灯，也不能只删装饰后不跑对应PG场景。

## 9. LF-042禁止扩展的内容

不合并统一订单服务表/Logo/迁移；不合并客户短信注册登录；不改持续公开受众/每日费用策略；不改User/手机号verified/管理员例外；不重设Pepper/JWT；不改UI视觉基线；不自动补历史Order/Booking；不做PG线上迁移、Docker替换、SSH、真实供应商调用或正式发布。

这些分别属于LF-043、044、045或后续精确发布。已有前置代码保留，先做逐文件评审；不通过reset/clean/stash恢复一个假想“纯f3”基线。审计完成只提供开始输入，后续实际实施仍需遵守对应任务授权。
