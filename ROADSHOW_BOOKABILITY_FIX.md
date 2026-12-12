# Roadshow：管理员与摄影师可预约设置修复

日期：2026-11-03。状态：CODE_COMPLETE / TEST_VERIFIED / BROWSER_VERIFIED_LOCAL / IMAGE_VERIFIED / DEPLOYED / SERVER_VERIFIED / PLATFORM_INTEGRATION_VERIFIED。真实User6已自行开启保存，用户确认B端与手机微信均可见；公开API独立读回包含User6。手机部分为用户实际操作确认，未伪装成操作者手机截图。

## 问题与结果

用户已确认微信预约成功且企业Web可见，随后发现公司创始管理员User6不在B、C端的可预约摄影师列表中。原因是创始成员默认 `is_bookable=false`，而成员页把公司管理员整段编辑区域隐藏；员工审批接口又正确禁止对管理员降权。因此不是两个客户端分别漏掉用户，也无需把管理员降级成摄影师。

补丁保留默认关闭，允许有效公司管理员单独设置本公司已激活摄影师/管理员的预约资格，包括自身。管理员可以同时接拍和管理公司。开启后由既有 `/companies/{id}/photographers` 目录同时供B端分配与C端选择；关闭后不再接受新预约选择，已有订单与管理员权限保留。微信预约页已有onShow/切换公司重新加载目录逻辑，不需要客户端重写。

普通staff仍不可预约；待审/停用成员不可通过该开关激活；公司暂停、账号停用、普通摄影师/客户/平台管理员、跨公司修改均继续受保护。原员工审核接口不能授予、降级或停用公司管理员。

## 修改文件

- `backend/app/schemas/company.py`：独立 `UpdateBookability`，严格布尔值，拒绝附加字段。
- `backend/app/services/companies.py`：同公司管理员授权、公司/成员锁定、有效成员及账号检查，仅更新 `is_bookable`。
- `backend/app/api/v1/companies.py`：新增独立PATCH，不变更旧接口。
- `backend/tests/test_company_tenancy.py`：管理员开关、目录/预约/订单闭环、跨公司/角色/激活/输入校验及管理员身份保护。
- `frontend/src/api/business.ts`：认证请求 `updateMemberBookability`。
- `frontend/src/pages/business/CompanyMembersPage.tsx`：管理员“允许客户预约／保存预约设置”、失败保留输入、保存结果及目录/session刷新；普通成员沿用已有设置。
- `frontend/src/pages/business/CompanyManagement.test.tsx`：开关双向、身份保护、失败重试、未激活不可编辑。
- `frontend/src/components/business/BookingConfirmation.tsx`：无可预约摄影师时，提示管理员可在成员页开启自己或摄影师。
- `scripts/roadshow/verify_bookability.py`：独立API及真实Edge交互验证。
- `deploy/roadshow/remote_bookability.py`、`scripts/roadshow/bookability_patch.py` 及对应guard测试：独立批准后执行一次API补丁发布，保留完整结果与连接记账。
- `ROADSHOW_API_CONTRACT.md`、`ROADSHOW_B2B2C_HANDOFF.md`、`ROADSHOW_ACCEPTANCE.md`、`deploy/roadshow/DEPLOYMENT_STATUS.json`：区分用户真实操作确认、本地验证、服务器部署和待确认的真实开关交互。

没有新增表或迁移，不更换认证实现，不修改微信/Harmony代码、首页粒子或全局设计系统。

## 请求示例

`PATCH /api/v1/company/members/{membership_id}/bookability`

鉴权：当前已审核公司的有效company_admin，JWT沿用现有认证客户端。路径使用成员ID，不使用用户ID冒充成员ID。

```json
{"is_bookable": true}
```

返回既有Membership结构，`role`、`status`、`approved_at`不变。关闭发送false。字符串"true"、整数1、null、缺字段或额外role/status/company字段均422。越权403，跨公司/不存在404，未激活成员409；未认证/停用调用者401。停用目标账号不可开启409。

## 实际验证

| 验证 | 最终结果 |
|---|---|
| 后端 `python -m pytest tests/test_company_tenancy.py -q --disable-warnings --tb=short` | 35 passed，1 warning，56.80秒；独立lensflow-pytest临时SQLite/上传，开发目录指纹保护与结束清理生效 |
| 前端 `npx vitest run src/pages/business/CompanyManagement.test.tsx src/components/business/BookingConfirmation.test.tsx` | 2套16 passed，11.74秒 |
| `npm run build` | TypeScript与Vite退出0 |
| `npm run lint` | 退出0，4项已有警告，无新增错误 |
| 后端修改文件Ruff | All checks passed |
| `python -m scripts.roadshow.verify_bookability` | 真实Edge＋独立FastAPI，8项通过；Mock SMS仅隔离注册，真实供应商调用0 |
| `python -m pytest scripts/roadshow/tests/test_bookability_patch.py -q --disable-warnings --tb=short` | 9 passed；无SSH、Docker、供应商调用 |
| 新API镜像及归档 | 本地构建、镜像内源码校验、归档成员/config核对通过 |

浏览器实际检查：管理员开关保存读回；共享摄影师目录出现/消失；C选择创始人创建真实测试预约；B界面分配创始人并生成Order；关闭后新选择422、已有Order仍可读；刷新恢复设置；桌面1440px浅色、390px深色无横向溢出；无未捕获页面异常。截图是隔离合成身份，不是云端真实User6界面。

截图：`docs/handoff/roadshow-evidence/bookability-01/admin-bookable-1440-light.png`、`admin-bookable-390-dark.png`；结果 `browser-result.json`。曾修正测试fixture复用已有关联订单、401预期、主题截图方式和Windows路径断言；失败尝试不算通过。

隔离服务已停止，临时数据库/上传/控制文件已清理。5188真实联调Web继续运行。

## 新包与发布边界

- API source：`32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781`。
- Linux/amd64 config：`sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583`。
- API归档：`artifacts/roadshow/20261103-113150-32e5191f538f/`，165710336 bytes，SHA256 `1b710619dd5b7b239bd56063fcc9638fa8b3d582b4ea27edd24fb57e07068a88`。
- 前端包：`artifacts/roadshow/web/20261103-113151-af693a7741c8/`，SHA256 `8a2972a03ac1e9befe200e01d97d4b11da2748f5dd01efe3239d05c499cfa631`；未公网发布。

准备阶段ECS为589647版本，公开只读目录为空。用户随后明确批准scope SHA256 `a8a992e89c6da6e06824d29d9ed4af01aeb870146b026d261ac5566f172b80f3`，一次新SSH在2026-11-03 19:45–19:47北京时间完成部署并关闭：归档SHA和精确config/source验证通过，单API已替换为32e519版本，proxy仅检查/reload一次。API容器 `2178ad04a4f544fa2c535b72b96129f2f21206a3d4d5067fa107356e1693557a`；f2/PG/proxy/卷/JWT/五层旧配置与认证截止/累计额度保持原样，新增第六层仅image及两个source字段。

服务器检查健康、OOM/RestartCount和资源限制通过；回环/公网health/ready200、匿名me401、公开目录200、新PATCH匿名401通过。没有调用供应商或修改成员设置。公开额外核验见 `bookability-patch-01/public-verification.json`；执行回执见 `result.json`，`connectionClosed=true`。原96MiB内存样本属于旧589647容器，不当作新API实测用量。

精确申请：`deploy/roadshow/BOOKABILITY_PATCH_APPROVAL.md`，获批后已按上述范围执行。该文件及bindings保留封存原文，不改写成事后许可。连接已消耗，不再重连。公司管理员现在可在5188成员页自行勾选保存；微信重新进入预约页刷新目录即可，无需再次发短信或创建预约。

## 验收边界与剩余项目

- 新补丁ECS实际部署：VERIFIED；真实User6开启后的B/C端可见：USER_CONFIRMED，公开API包含User6：INDEPENDENT_READBACK_VERIFIED。证据 `bookability-patch-01/real-user-bookability-verification.json`。
- 用户确认成功的新云端Booking编号及独立读取：NOT_VERIFIED，没有猜测编号或追加预约。
- Harmony真机、第二位真实B摄影师、多公司真实身份隔离、真实照片至正式交付：NOT_VERIFIED；既有隔离验证保持独立。
