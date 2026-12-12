# 实际测试结果

全后端：{"status": "PASS", "total": 857, "passed": 698, "failed": 0, "errors": 0, "skipped": 159}。原PG专用套件（含guard）：{"status": "PASS", "total": 173, "passed": 173, "failed": 0, "errors": 0, "skipped": 0}。新增PG18：{"status": "PASS", "total": 28, "passed": 28, "failed": 0, "errors": 0, "skipped": 0}。新增PG16：{"status": "NOT_VERIFIED", "reason": "SSH_BANNER_UNAVAILABLE; do not infer remote container completion"}。

操作门禁18项通过；独立网络诊断11项通过；readiness/health定向30项通过；相关auth/customer等163项通过。新增Staging文件按backend Ruff规则检查通过，compileall通过。已部署版本实际镜像构建成功，raw失败/修复记录保留；远端完整构建/PG16日志未回收到本地。

复现：python scripts/staging/baseline.py --run 新唯一批次；run_postgres.py existing/s1 --run 新唯一批次；python -m unittest discover -s scripts/staging/unit_tests -v；run_e2e.py --run 新唯一批次。本机PG launcher只适用于其刚初始化、带owner记录的独占cluster。不能盲用主backend/.env启动pytest或迁移。

初次baseline漏带文档中构造JPEG/来源清单，3项失败；补齐白名单fixture后全量通过。S1夹具曾因错误close_all方法、维护超时、配置与路径问题失败，均保留原始记录。没有删旧测试使结果变绿。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。
