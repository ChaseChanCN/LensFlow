# Identity Foundation & R3.1 本地收尾验收

日期：2026-11-09，Asia/Shanghai。依据用户恢复指令及 [阶段交接](LENSFLOW_IDENTITY_R3_1_HANDOFF.md) 第 11 节 A 续接。没有重新设计 Dashboard，没有切换正式路由。

## 结论及验证边界

| 标记 | 当前结论 |
| --- | --- |
| IMPLEMENTED_LOCAL | 前轮身份体系及 R3.1 保留；本轮仅修复鼠标光晕在 touch 输入后残留的生命周期问题。 |
| TEST_VERIFIED | 前轮日志复核：后端 362、前端 165 项通过；本轮定向 6 文件 135 项通过，含新 hook 测试；TypeScript/Vite 和 Oxlint 通过。不同轮次存在重叠，不累加为独立覆盖总数。 |
| BROWSER_VERIFIED | 真实 5173 React、8002 本地 FastAPI：资源入口、详情返回筛选及滚动、浅色指针序列、活动错误/恢复、日期详情/键盘、摄影师密码登录和深浅窄屏分区补验。 |
| COMPANY_APPROVED | 本地公司 #1 仍 approved；成员身份和目录以本轮真实 GET 复核。只代表此 owned 本地测试库。 |
| R3_1_VERIFIED | **限本地受控账号与下文列出的桌面/响应式/API 场景**，足以供用户审查候选；不是全平台验收通过或正式切换批准。触摸取消仅单元测试通过，真实触屏仍未验证。 |
| PHONE_VERIFIED | 未达到。三个 B 端账号和附加客户仍为 controlled_fixture。 |
| REMOTE_NOT_DEPLOYED | 本轮无 SSH、远端迁移、镜像替换、发信或部署。 |
| NOT_VERIFIED | 真实触屏、真实 SMS/SMTP 送达、微信/HarmonyOS 真机、在线 PostgreSQL、云端身份最终状态和正式 R3.1 发布。 |

## 本轮真正修改的产品代码

- `frontend/src/components/effects/useCardCursorGlow.ts`：touch pointermove 和 pointerdown 复用现有 clear，取消待处理 RAF，沿用原 160ms 淡出、180ms 后移除状态。保留桌面鼠标行为和原光晕 CSS；颜色、20px 渐变范围、6px 模糊及强度均不变。
- 新增 `frontend/src/components/effects/useCardCursorGlow.test.tsx`：13 项 synthetic jsdom 测试，覆盖坐标、RAF 合并、leave、触摸取消、纯触摸不激活及卸载清理。测试并非浏览器真实触摸输入。

没有修改认证、公司权限、数据库迁移、R2/R3.1 页面源码、Orders、PhotoWorkbench、LandingPage、图片处理引擎或客户端。工作树原有大量未提交成果保留，没有 commit/push、stash/reset/clean 或切换分支。改前 hook 副本保存在 `.agentwork/identity-r31-closeout/glow-touch-baseline/`。

## 服务与身份现场

已通过 HTTP 和准确进程信息复核，而不是仅依靠没有返回数据的系统端口查询：

- `127.0.0.1:5173`：PID 17468，主树 Vite，配置仍代理 8002。
- `127.0.0.1:8002`：PID 29172，原 owned wrapper，`/health` 返回 LensFlow、env=test。继续使用 `.demo/data/lensflow.sqlite`。没有重启服务、运行 reset 或重复启动 launcher。
- 最初尝试启动的临时服务未启动成功：旧 venv 缺 pyvenv.cfg；外部 Vite 配置的临时写入受文件边界限制，本地配置随后严格拒绝占用中的 5173。没有改为其他端口或终止原服务；未使用的两个临时启动文件已移除。当前服务使用已存在的系统 Python312，不声称损坏 venv 已修复。
- 没有操作旧 8001 或额外 5174；清理它们不是验收必要步骤。

本轮通过现有密码登录/API 读取，未打印 DPAPI 凭据、Token 或验证码。读取结果详见 [closeout-api-state.json](identity-r3-1-evidence/closeout-api-state.json)：

| 本地用户 | 复核结果 |
| --- | --- |
| 平台 #1 | 无 membership、订单列表空；读取订单 #1 为 403。 |
| 公司管理员 #2 | active company_admin，is_photographer=true、is_bookable=false；公司订单 #1/#2。没有再次切换能力。 |
| 摄影师 #3 | active photographer，is_photographer=true、is_bookable=true；仅订单 #1；成员列表 403。 |
| 附加客户 #4 | 客户摄影师目录仅含 #3，不含 #2。 |

Schema `f3c4a7b9d10e`、integrity=ok、FK 错误 0；users=4、公司=1、成员=2、预约=3、订单=2、照片=2、timeline=6、rendition=0，与暂停快照一致。没有创建预约、订单、成品、发布交付或修改成员。实际登录/注销采用正常会话流程；以上业务表计数不是“整个数据库字节不变”的声明。

## 浏览器补验与证据

全部来自真实 React 应用和该本地 API，不是静态 HTML、浏览器 Token 注入或伪造业务响应。新增截图范围以 [screenshot-manifest.json](identity-r3-1-evidence/screenshot-manifest.json) 的实际尺寸、格式和 capture_scope 为准，不以文件名推断。

| 任务 | 实际操作与结果 | 主要截图 |
| --- | --- | --- |
| 预约资源 | 从 R3.1 点击预约管理，选待确认，进入 #3，再按页面返回；URL status=pending 保留。通过浏览器历史回候选。没有确认预约。 | `closeout-booking-detail.jpg` |
| 订单资源 | 从候选进入订单，选进行中并搜索2，进入订单#2；页面返回保留 stage=active、q=2。私有图片及真实分析结果加载。 | `closeout-order-detail.jpg` |
| 成品资源 | 进入真实成品库，返回0条和正确空态/修图下一步；通过浏览器历史返回候选。没有为填充页面生成成品。 | `closeout-rendition-empty.jpg` |
| 团队/工作室 | 管理员入口显示独立摄影能力/预约资格；摄影师点击工作室状态显示已审核/已激活/摄影师，不出现管理员控件。摄影师返回候选前后 scrollY 均368。 | `closeout-members-readonly.jpg`、`closeout-photographer-company-status.jpg` |
| 活动详情 | 最近90天、当天3条订单状态变更、展开统计口径；ArrowLeft 从11-09移至11-02并更新详情，没有跳入虚构路由。 | `closeout-activity-detail-light.jpg` |
| 活动失败恢复 | 原 owned wrapper 短时返回真实 HTTP503，滚动到错误区后拍照；在 finally 清理唯一 flag，点击重试恢复真实3条记录。 | `closeout-activity-error-visible.jpg`、`closeout-activity-recovered.jpg` |
| 浅色光晕 | 对资源卡的非操作空白区输入真实指针定位点击：左上坐标约19/20、中央171/65、右下323/115；离开先idle后属性清空。未注入浏览器事件。 | `closeout-glow-light-upper-left.jpg`、`...center.jpg`、`...lower-right.jpg`、`...leave.jpg` |
| 窄屏 | 390px 深浅分别检查首屏、资源区、活动区，documentWidth=390，日期详情和资源焦点可见。分屏不等同于一张全页截图。 | `closeout-admin-390-{light,dark}-{top,resources,activity}.jpg` |
| 当前角色现场 | 实际密码登录摄影师，焦点订单#1，工作室资源可读；最后恢复管理员#2的候选页。 | `closeout-photographer-1440-light.jpg`、`closeout-admin-1440-light-final.jpg` |

光晕序列证明实际鼠标位置跟随及清理，**不是无按键悬停或真实触摸测试**。当前浏览器已文档化输入 API 没有 touch/tap 入口；未通过 evaluate/dispatchEvent 伪装真机触摸。代码的触摸取消已由13项独立单元测试覆盖，设备层仍 NOT_VERIFIED。

390全页截图尝试失败，没有声称取得全页图；已保留分屏。`closeout-admin-1280-dark.jpg` 实际是偏好弹窗打开时的截图，背景虚化，**不用于1280工作台布局通过**；1280布局继续参考前轮有效深浅截图。最终索引标记不合格用途，保留原图不掩盖失败。

原 `photographer-activity-api-failure.jpg` 没有拍到错误区，保留为历史文件但撤销其错误视觉证明用途。原角色联系图是派生拼图，不额外计一次浏览器验收。截图扩展名为png但实际JPEG的情况在索引中按真实格式记录。

交互与实际读回数据见 [closeout-browser-checks.json](identity-r3-1-evidence/closeout-browser-checks.json)。本轮浏览器日志 API 返回无 captured error；503 以受控 API 故障、页面错误提示及清理后重试证明，不等同于生产日志审查。临时 viewport 已 reset，候选标签保留；原远端网站标签未操作。

## 测试与源码证据

本轮实际命令（frontend目录）：

```text
npx vitest run --config vite.config.ts src/components/effects/useCardCursorGlow.test.tsx src/components/effects/Effects.test.tsx src/components/Layout.test.tsx src/pages/photographer/DashboardR3Preview.test.tsx src/components/workspace/WorkActivity.test.tsx src/utils/businessNavigation.test.ts
npm run build
npm run lint
```

- 定向 Vitest：**6 files / 135 passed**；日志 [closeout-targeted-tests.log](identity-r3-1-evidence/closeout-targeted-tests.log)。之前先跑hook+Effects的30项是该135项的子集，不能再相加。
- Build：**通过**，包含 tsc -b 和 Vite；[closeout-build.log](identity-r3-1-evidence/closeout-build.log)。
- Oxlint：退出0，原6项警告；[closeout-lint.log](identity-r3-1-evidence/closeout-lint.log)。未关闭检查。
- 前轮后端256+106、前端79+86的日志仍存在并已读回核对。本轮无后端修改，不重复大套回归、数据重置或迁移。前轮 SQLite 演练与 PG offline DDL 的边界不变。
- [closeout-source-sha256.json](identity-r3-1-evidence/closeout-source-sha256.json) 冻结81个相关文件的当前 SHA256。它补充旧 targeted comparison，**不是整仓改动归属，也不能倒推历史测试当时的所有源码哈希**。

## 留给后续的事项

本地11A的必要收尾已做；真实触屏作为明确受工具限制的缺项保留。正式R2仍在 `/dashboard`，R3.1仍在 `/dev/dashboard-r3`，切换需要用户视觉确认。真实SMS、SMTP、微信/HarmonyOS设备和在线PG需其外部条件；云端目标/备份/迁移/清理/发布必须另立准确方案并获批准，不能沿用历史SSH预算。本轮到此停止，不自动发布候选。
