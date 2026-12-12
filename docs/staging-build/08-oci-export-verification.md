# S1-Build — 归档复验

新增独立流式解析工具验证Docker/OCI归档，检查路径/重复/链接、config ID、每层diff_id及tar结构、OCI size/digest和gzip解压预算。合成归档单测只证明验证器行为，不证明生产镜像导出。真实导出后需另一Python进程复验。Docker/OCI导出支持度、重复无缓存构建Image ID是否相同，只有实际执行后记录。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
