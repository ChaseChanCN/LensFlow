# LensFlow Web Auth — M2 接管与验收

日期：2026-11-02。工作树：`C:\Users\Chase\Desktop\LensFlow`，分支 `design-system`，起始 HEAD `02eeb17bf3e7c35be9486bf84e0d854098450e81`。仓库已有大量未提交产品成果；本轮未切分支、reset、clean、commit 或 push，未部署服务器。

本文件只覆盖 Web 认证接入；后端实现和唯一接口定义见同目录 `SHARED_API_CONTRACT.md`、`AUTH_SMS_M2_HANDOFF.md`。新增后端认证语义尚未发布到 ECS。

## 已实现

- 默认使用 +86 手机号和真实 API Challenge 进行短信登录；验证码响应不包含明文验证码。发送后按服务端 `resend_after` 倒计时，手机号变动后废弃前次 Challenge。
- 保留显式密码登录入口，供管理员及后端兼容开关允许的既有账号使用。摄影师已有身份不会因新注册权限收紧而被前端改写。
- 保留显式旧账号关联：同一次操作证明旧邮箱密码与本次手机号验证码，不按历史手机号自动合并用户。
- 注册仅提交 `role=client`，不提供摄影师、管理员自选入口；若响应意外返回高权限角色，前端拒绝安装该注册会话。
- 认证请求支持 AbortSignal，切换模式、卸载页面及变更手机号会取消或忽略过时请求；旧请求结果不能覆盖新会话。
- `delivery_status=mock` 时明确显示“测试验证码已生成，未发送真实短信”，不把 Mock 当作供应商送达。
- 登录安装 Token 与 User 使用一次状态更新；User 的 email/phone 可为空，符合短信账户后端响应。
- ProtectedRoute 对持久化或其他标签页同步来的 Token 先调用 `/auth/me`，核对服务器用户与角色后才挂载私有页面。401 清会话；网络/服务故障显示可重试状态，不据此授权放行，也不静默丢弃会话。
- 已完成身份验证的当前 Token 不会在每个路由重复触发恢复请求。JWT exp 只用作本地到期退出提示，不能替代服务端鉴权。
- 401 拦截按请求当时的 Authorization 与当前会话 Token 匹配；验证码/密码输入错误留在表单，旧业务请求 401 不会注销新账号。
- Layout 退出按钮接通既有 `/auth/logout`，失败时仍清理本机状态并提示服务器撤销未确认。迟到的旧退出请求不会清理新会话。
- Token、用户或角色改变时取消并清除 React Query 私有缓存；跨标签页登录状态变化和本地 JWT 到期同样清理缓存。

## 修改文件

认证请求与状态：

- `frontend/src/api/auth.ts`
- `frontend/src/api/client.ts`
- `frontend/src/stores/auth.ts`
- `frontend/src/types/index.ts`（仅用户 email/phone 可空性）

认证界面：

- `frontend/src/pages/auth/LoginPage.tsx`
- `frontend/src/pages/auth/RegisterPage.tsx`
- `frontend/src/pages/auth/SmsFields.tsx`（新增，共用手机号/验证码输入）
- `frontend/src/pages/auth/smsState.ts`（新增）
- `frontend/src/pages/auth/useAuthRequest.ts`（新增，取消与过时请求保护）

必要集成：

- `frontend/src/components/ProtectedRoute.tsx`
- `frontend/src/components/AuthQueryBoundary.tsx`（新增，当前会话缓存与到期清理）
- `frontend/src/components/Layout.tsx`（仅退出 API 接线及反馈）
- `frontend/src/App.tsx`（仅挂入 AuthQueryBoundary）

测试：

- `frontend/src/api/auth.test.ts`（新增）
- `frontend/src/components/AuthQueryBoundary.test.tsx`（新增）
- `frontend/src/components/ProtectedRoute.test.tsx`
- `frontend/src/components/Layout.test.tsx`
- `frontend/src/pages/auth/LoginPage.test.tsx`
- `frontend/src/pages/auth/RegisterPage.test.tsx`
- `frontend/src/pages/photographer/PhotoEditorPage.test.tsx`（仅将既有测试会话标为已核验，原编辑交互继续回归）

未修改全局视觉设计、首页人物粒子、修图算法、Delivery 状态机或正在运行的 Docker 配置。

## 实际测试

在 `frontend` 目录运行：

```text
node node_modules/vitest/vitest.mjs run src/pages/auth/LoginPage.test.tsx src/pages/auth/RegisterPage.test.tsx src/api/auth.test.ts src/components/ProtectedRoute.test.tsx src/components/Layout.test.tsx src/components/AuthQueryBoundary.test.tsx src/pages/photographer/PhotoEditorPage.test.tsx --maxWorkers=1 --no-file-parallelism --reporter=dot
npm run build
npm run lint
```

结果：7 个测试文件、**41 项测试通过**，退出码 0；TypeScript 与 Vite 构建通过；Lint 退出码 0。保留 4 条已有警告：DarkroomVideoBackground 的两条 set-state-in-effect、ParticlePortrait 的 Hook 依赖、AssetGrid 的 incompatible-library。本轮新增认证代码没有 Lint 警告。

证据：`artifacts/m2-auth/web/tests.log`、`build.log`、`lint.log`。

测试覆盖默认 SMS、Challenge/用途匹配、短信和密码登录、client 注册、角色响应异常拒绝、旧账号双重证明、失败重试、卸载取消、迟到响应、认证错误 401 与业务旧 401 的区分、服务器会话恢复、网络故障阻断、Token-only 恢复、退出成功/失败、本地 JWT 到期、跨账号/跨标签页缓存隔离及原有修图页面交互。

这些属于 DOM/工程验证，不等于真实供应商发信或浏览器完整业务联调。

## 实际浏览器：NOT_VERIFIED

本轮专用 Vite 曾监听 `127.0.0.1:5183`，仅代理根任务准备的轻量隔离后端 `127.0.0.1:59293`；没有向公网真实账户发送写请求。

使用本机已有 Puppeteer Core 25.14.0 与 Edge 156.0.4314.50，独立 Headless 启动两次分别在启动阶段出现退出 Code 0、Target closed；均未完成页面交互，因此没有生成“浏览器通过”结论或伪造截图。详细固定错误见 `artifacts/m2-auth/web/browser-not-verified.json`。根任务另外尝试的原生浏览器工具初始化故障由总报告记录。

已核对进程命令行和端口归属，仅停止本轮启动的 5183 Vite；原 5173 服务（PID 24960）保留。清理证据为 `artifacts/m2-auth/web/vite-cleanup.json`。轻量后端与私有控制文件由根任务统一清理，未将临时凭据或验证码复制到测试证据。

## 尚未验证与限制

- 实际浏览器桌面/窄屏/主题截图、真实登录交互：NOT_VERIFIED，受上述浏览器启动故障影响。
- 阿里云真实短信发送、供应商回执、真实客户登录：NOT_VERIFIED；本轮使用隔离 Mock。
- 新后端迁移、服务器 JWT 撤销语义及新增认证能力上线：NOT_VERIFIED，不在本轮远端写入范围。
- 现有浏览器 Token 保留在 localStorage。本轮未将整体认证方式重构成 HttpOnly Cookie；仍需保持既有 XSS 防护与 JWT 使用规范。
- 网络未知结果不会自动重放短信计费请求。表单保留输入并明确显示后端错误，后续可在不重复发信的前提下进一步细化未知送达结果的恢复提示。

## 后续独立验收

浏览器工具修复后，应复用轻量隔离环境完成 SMS 默认入口、Mock 标识、client 注册、刷新 `/auth/me`、退出旧 JWT 401、密码兼容、错误重试与窄屏布局。完成本地迁移和多端契约验收后，再通过单独的 Staging 发布申请升级后端；不向旧 ECS 热更新本轮代码。
