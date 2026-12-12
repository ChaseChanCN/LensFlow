# S1-Build — 镜像身份

Source SHA、context SHA、config/Image ID、OCI manifest/index JSON摘要、registry RepoDigest、archive SHA分别记录。Docker save准确标为Docker Archive；OCI layout需真实oci-layout/index/descriptor/blob/config/layer链核验。不把Source SHA当镜像摘要。没有实际镜像时ID与Digest保持null/NOT_VERIFIED；没有registry digest准确标REGISTRY_DIGEST_NOT_AVAILABLE。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
