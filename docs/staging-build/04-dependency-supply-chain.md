# S1-Build — 依赖供应链

49项冻结wheel真实SHA/大小/版本/CPython3.12/manylinux标签核验通过，但原闭包缺uvicorn[standard]的4项。用户明确批准后，仅从pypi.org/files.pythonhosted.org HTTPS下载httptools/uvloop/watchfiles/websockets稳定兼容wheel，校验官方JSON SHA，不改原49版本。新锁53项，完整运行依赖/extras闭包通过；不编译sdist、不读取pip凭据/未知镜像源。原始缺口与完成记录均保留。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
