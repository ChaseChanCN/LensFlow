# LF-042 修图审阅 API 契约

请求使用 `Authorization: Bearer <JWT>`。新客户路由同时支持普通 client JWT 和通过 canonical 客户身份校验的 customer-scoped JWT。旧路由保留原有的客户 scope 路由边界，使用 scoped JWT 的客户端走新审阅路由。

## 读取完整当前快照

`GET /api/v1/customer/orders/{order_id}/retouch-review` 返回 200，含 `order_id`、`status`、`editable` 及按任务 ID 排序的 `versions`。版本对象含 `task_id`、`version_id`、`version_no`、`uploaded_at`、`status` 和 `preview_available`。响应无存储地址，使用 `Cache-Control: private, no-store`。

`editable=true` 要求订单处于 `WAITING_CLIENT_CONFIRM`，最多 100 个任务，并且每个任务都具备当前可审阅版本。已有历次单任务确认记录的任务也要纳入此次版本集合。

## 提交确认或反馈

`POST /api/v1/customer/orders/{order_id}/retouch-review` 成功返回 200 和提交后快照。以下 ID 仅用于说明字段。

```json
{
  "action": "confirm",
  "expected_versions": [{"task_id": 12, "version_id": 31}]
}
```

```json
{
  "action": "feedback",
  "task_id": 12,
  "content": "请保留肤色",
  "expected_versions": [{"task_id": 12, "version_id": 31}]
}
```

- `expected_versions` 包含客户审阅的完整集合，长度为 1–100，数组顺序不限。每个任务 ID 只能出现一次。任务与版本 ID 为严格的正整数，最大值为 2147483647。
- 反馈的 `task_id` 必须属于该集合。内容为 1–2000 字符且去掉首尾空白后非空。确认请求只接受 `action` 和 `expected_versions`。请求及版本对象均拒绝额外字段。
- 确认成功后进入 `WAITING_DELIVERY`。反馈成功后退回 `RETOUCHING`。两者均结束当前审阅轮次。

| 返回 | 行为 |
| --- | --- |
| 409 `CONFLICT` | 版本过期、集合不匹配、版本未发布、订单阶段变化、反馈任务不属于集合或已提交。重新读取并审阅当前快照。 |
| 409 `RETOUCH_REVIEW_REQUIRED` | 旧接口缺少版本集合，或调用通用状态入口提交客户审阅决定。升级调用并重新读取审阅快照。 |
| 422 | 必填字段缺失、显式空版本集合、重复任务、非法 ID、额外字段、空白反馈或其他 schema 错误。新入口无请求体也返回 422。 |
| 401 / 403 / 404 | canonical 身份、角色、作用域、资源和租户判断。 |
| 503 | 数据库暂不可用。网络结果未知时先重新读取订单与审阅状态。 |

## 旧路由

| 路由 | 兼容契约 |
| --- | --- |
| `POST /api/v1/orders/{order_id}/confirm-retouch` | 请求体只提交 `expected_versions`。200 返回订单首个 `RetouchTaskResponse`。无请求体的有权客户收到 409 `RETOUCH_REVIEW_REQUIRED`。 |
| `POST /api/v1/retouch-tasks/{task_id}/feedback` | 提交 `content` 和完整 `expected_versions`。路径中的任务为反馈对象。201 返回原 `RetouchFeedbackResponse`，其中 `version_id` 是客户提交的版本。合法旧载荷缺少集合时返回 409 `RETOUCH_REVIEW_REQUIRED`。 |
| `PATCH /api/v1/retouch-tasks/{task_id}/status` | 有权普通客户收到 409 `RETOUCH_REVIEW_REQUIRED`。具备独立摄影能力和对象写权限的摄影师可在待修图或修图中将未确认的适用任务置为 `pending` 或 `in_progress`。上传版本是设置 `preview_uploaded` 的入口。 |
| `PATCH /api/v1/orders/{order_id}/status` | 客户审阅状态转换和保留的审阅事件须走审阅决定。合法摄影师仍可从修图中推进到待客户审阅。 |

## 媒体

修图 `MediaGrant` 只接受 `kind=retouch`、`variant=preview`、`size=1024`。兑换使用 `Authorization: MediaGrant <token>`。短期凭证绑定当前客户、订单、版本、存储标识和审阅轮次。更换版本使被替换版本的凭证失效，反馈或确认结束当前轮次。重新开始审阅后领取新凭证。原图下载不在此权限范围内。
