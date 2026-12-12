# V3 前端与最新版后端联调

状态 **VERIFIED_FRONTEND_BACKEND_INTEGRATION — LOCAL_ONLY**，远端未联调。

实际使用当前工作树前端，Vite `http://127.0.0.1:5191` 的同源 `/api` 代理指向本地独占PG16/API/Nginx入口55917。未修改前端源码、全局UI、首页粒子、认证契约或CORS；未注入localStorage/JWT，合成账号在真实登录表单输入后由后端校验密码。

实际浏览器完成：登录、Dashboard真实订单、Orders、OrderDetail、两张照片AI分析、Catalog、编辑器、鼠标滚轮缩放100→145.9%、拖拽平移、切到第二张及返回、草稿0.7EV保存和刷新恢复、保存新V2、订单/全局交付库、两个真实JPEG缩略图、大图640×360、订单2空结果。容器重启后仍能读取两版本。另一摄影师真实登录后访问订单1编辑器，被拒绝且工具禁用。

证据目录 `artifacts/staging-deploy-v3/browser/`：01–14实际页面JPG及 `browser-checks.json`。07是首次刷新过程中的加载中间态，不作为草稿恢复成功依据；14等待0.7EV及“已显示服务端校对结果”后截图，`loaded-refresh-restores-0.7EV-authoritative` DOM记录也确认曝光0.7、草稿已保存、V2已保存。该数据是明确的合成JPEG，非真实客户照片。正常流程日志检查无warning/error；越权测试中的403网络错误为预期安全拒绝，不能描述成所有场景完全无错误。

最新 `npm run build`（含tsc -b及Vite）exit0；`npm run lint` exit0，保留4条既有warning（ParticlePortrait、AssetGrid、DarkroomVideoBackground）。本轮前端源码没有变动，未重复执行先前453项组件测试，旧结果不冒充本轮执行。

尚未验证：服务器隧道、远端浏览器E2E、公网HTTPS、真实SMS、微信/HarmonyOS客户端、此次部署专门的窄屏/双主题矩阵。旧UI视觉验收不替代远端验收。

本次临时5191前端及本地三容器在验收后已准确核对归属并停止，数据卷保留；上述URL是验收时入口，并非持续运行承诺。原演示服务未停止，证据见 `artifacts/staging-deploy-v3/local-stop-01/`。
