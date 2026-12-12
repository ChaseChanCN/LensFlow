# M2-R2 独立 Web 前端发布申请

状态：**LOCAL_CANDIDATE_VERIFIED / NOT_PUBLISHED / SEPARATE_APPROVAL_REQUIRED**。

本文件提交独立前端候选成果，不授予远端写入。M2-R2 PILOT-01 已使用的单次 SSH 与 API 升级许可不覆盖前端发布，不能复用或自动重连。

## 已完成的发布物与实际验收

- 候选目录：`artifacts/m2-r2/web/20261102-76c3b8185f6a`。
- 前端 Source SHA256：`76c3b8185f6aab8a8c5331ca8a342f406a80565b555d8ef007415eb3ffb1405b`，270个源文件，前后逐文件核验一致。
- 静态归档：`lensflow-m2-web.tar`，4,843,520 bytes、36个静态文件。
- Archive SHA256：`d949c6cf07facd8d81d02f0fee87921c0f63cfdacaf7d978b58c747e1bd44edc`。逐成员解包读回大小/SHA核对通过，未解压到远端。
- 正式构建使用默认 `vite.config.ts`、production配置与同源 `/api/v1`。本机验收代理、受控客户ID、私密观测代码未进入正式包；实际密钥和参与手机号扫描命中为0。
- `npm run build`（含TypeScript）通过；Lint退出0、保留4条既有警告。使用基础Vite配置执行6个认证测试文件，29 passed。设计系统专用测试配置只收集UI组件，不用于本次Auth回归。
- 实际电脑浏览器操作已通过：真实短信实收、验证码登录、客户User ID 5、本人预约2、整页刷新后的服务端me、退出及同一Token被401拒绝。
- 桌面/390px深浅主题、密码兼容入口和注册UI已由实际Edge渲染验证；网络失败恢复为明确的拦截式UI测试，未计为真实短信发送。

`release.json`和`source-manifest.json`位于候选目录；真实结果见 `docs/handoff/m2-r2-evidence/web-real-auth-events.json`。

## 申请拟采用的变更边界

只发布核实归属后的LensFlow静态资源；只替换前端版本，不改API镜像、数据库、JWT、Provider开关、CDN/DNS/安全组或其他项目。保留可回退的原静态版本，验证新index与所有hash资源、/login和/client直达刷新、深浅模式与窄屏、SMS及管理员密码兼容入口。

**目前不能批准执行写入的两个前置条件：**

1. 现有公网静态document root、当前资源manifest、目录归属和原静态回退版本尚未通过本轮只读检查确定。不能把本机dist或API回环proxy路径猜作公网静态根目录。后续需独立、精确的单次只读范围，仅核对本Project和lensflow.icu的静态位置；不读取其他项目文件、私钥或凭据。获得这些事实后再封存包含准确绝对目录的前端写入范围。
2. 后端本轮为受限试点，仅一个获准手机号/微信主体，截止北京时间 **2026-11-03 01:39:37**。候选包不代表公众SMS注册已开放。前端发布窗口必须与获准的后端认证窗口和预算相符；长期公众开放需要独立批准，不得通过修改环境名、删门禁或重新生成身份Pepper绕过。

## 必须保留的当前认证状态

- 当前API Source `933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f`，数据库e1，不回滚旧Auth或再次迁移。
- 启动配置必须保留原Compose、M2-R1 override，以及 `/opt/lensflow-staging-v3/releases/m2-r2-933d83ab28e1-01/compose.private-pilot.json`。
- **R2首次启用时生成/保留的SMS和WeChat身份Pepper现已承载真实身份，不得丢弃或重新随机生成。** 私密overlay不进入Web包，不复制到前端目录，不在报告内展开。JWT和PG凭据保持原值。
- 前端回退仅涉及静态文件；不得作为回退动作替换后端或恢复覆盖活库。原静态版本的登录兼容性也需先检查，不能假定旧页面支持新SMS客户。

## 当前申请结论

候选包和真实联调证据已提交；**尚未上传、覆盖任何公网前端资源，未执行前端发布**。下一次操作应先确认精确静态目标与试点延续边界，再进行独立审批，不重复构建旧S1部署工具或三镜像。
