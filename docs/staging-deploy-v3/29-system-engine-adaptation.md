# 复用系统Engine：适配边界与前置条件

依据28的真实运行状态及用户专供LensFlow用途确认，后续复用系统Engine。此文件记录适配决定，不是远端执行批准。

## 需要保留与取消的对象

- 保留/usr/bin/dockerd、/usr/bin/containerd、现有docker.service/docker.socket/containerd.service及默认socket的当前状态，不改global daemon.json、启动参数或存储根目录。
- 取消独立dockerd静态安装、独立Engine data-root/exec-root/socket及其专属daemon service。既有H02工具不能原样执行；其假设和止损方式都依赖独立daemon。
- 继续复用已冻结产品源码0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6、三镜像归档、当前迁移和真实业务测试；本阶段不重建产品或修改前端。

## 复用前仍缺的机器事实

原任务Phase F明确要求：选择系统已有Engine前，验证状态与其他项目资源归属。用户说明用途不能替代这一验证。

需要一次严格只读、固定字段的Engine查询：版本/API、Engine ID、OS/架构、存储/cgroup driver、DockerRootDir及容器计数；所有容器ID/名称/状态/镜像ID/Compose project与owner标签；网络ID/名称/driver/子网/project/owner；卷名称/driver/project/owner。不得读取容器Env、命令、日志、文件内容或卷内数据，不导出任意标签/凭据；不得调用start/stop/create/prune等写入操作。

对结果必须完整计数和保留missing/error，不把查询失败、截断清单或无返回伪装成空Engine。未归属或冲突对象只记录并停止，不自动修复/删除。最终查询工具及新只读/部署连接须在准确范围封存后获批，当前未执行这些调用。

## 本地代码适配点

1. Engine客户端：固定使用已识别的系统socket，隔离CLI配置/环境并验证Engine身份；全局Docker资源清单作为只读基线，不采用“整个Engine必须只有本次3个镜像”的旧校验。
2. 宿主守卫：允许已确认的系统服务及其进程作为原始基线，持续比较其身份/重启计数/状态；仍检查其他服务、端口、防火墙/转发、路由、资源余量。不能只删掉GUARD_FOREIGN_DOCKER_UNIT而保留其余错误假设。
3. 容器与命名：全新namespace、owner、PG和卷/网络，查重且不复用业务卷；保持非root、只读rootfs、资源上限、单worker/render/pool2+0及回环发布。
4. 镜像：验证归档和实际导入config/rootfs/平台映射，保留既有镜像；不覆盖未知标签或删除缓存。
5. 止损：只针对本次经即时归属确认的容器，不停止/disable系统Docker/containerd或清理全局Engine；保留卷和失败证据。
6. 持久性：使用已有Engine的正常服务生命周期及本次容器restart策略，取消独立daemon enable步骤；不声称整机重启恢复已验证。

以上代码适配需要结合实际Engine元数据完成。准确资源、入口、预算、测试和回滚范围重新封存后才提交写入批准；既有H01/H02批准不自动转为共享系统Engine写入权限。
