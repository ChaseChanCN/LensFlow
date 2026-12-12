# 阻碍与外部条件

1. 当前SSH banner超时，需管理控制台确认主机状态与本轮独占PG16测试容器，收集最终退出、catalog清理和资源姿态；不能影响其他服务。
2. 公网阶段仍需具体测试域名、DNS控制权/解析、证书方案、访问网络范围及数据/密钥保管要求。仅提供服务器IP/账号不构成这些条件齐备。
3. 微信AppID主体/权限/额度、服务端受控启用、SMS测试通道及审核后的账户隐私说明缺失，均保持关闭。
4. 微信iOS/Android和HarmonyOS设备未提供；开发CA与回环地址不满足合法HTTPS验收。
5. 后续需验证长期运行/主机重启恢复、容量和共享Staging合成数据的安全生命周期。

当前允许继续源码/契约与隔离后端联调准备，不能直接让客户端切Live、解除媒体门禁或上线。用户尚未补齐的信息不按默认选项视作批准。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。


控制台仅检查本轮独占 Docker，不使用主机默认 Docker 或通用清理命令：

```sh
/opt/lensflow-staging-s1-20261024/docker/docker -H unix:///opt/lensflow-staging-s1-20261024/docker.sock inspect --format '{{.State.Status}} {{index .Config.Labels "lensflow.s1.owner"}}' lensflow_s1_7559cb5ce249331c-pg16-audit-01
```

预期owner为 `s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886`。只在名称和owner都吻合且仍运行时，可停止该单个测试容器；保留容器日志和卷，不操作db/api/proxy或其他服务。若owner不符则拒绝操作。原始PG16日志在 `/opt/lensflow-staging-s1-20261024/pg16-audit.log`，退出码文件 `pg16-audit.exit`，实际部署构建日志为 `build-release9.log`。
