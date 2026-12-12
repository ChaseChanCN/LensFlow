# 回滚后新基线

当前REMOTE_BASELINE_NOT_VERIFIED，远端记录为NOT_EXECUTED_REMOTE_AUTHORIZATION_REQUIRED。没有复用旧地址、TOFU pin、容器ID、OID或回滚前资源快照作为新基线，当前主机身份和运行版本均为空/未知。

本地主项目仍为design-system分支、HEAD02eeb17bf3e7c35be9486bf84e0d854098450e81；既有未提交业务/微信桥接/S1改动保留。微信共享主项目Git common-dir，鸿蒙为独立仓库，均只读。实际值及变更列表由workspace-before/after和protected-roots记录，不切换分支或操作索引。

本轮指纹策略S1_RB_PUBLIC_SOURCE_V1排除.cache、.runtime、.wheelhouse、依赖/构建缓存、真实.env、私钥及数据库文件，流式校验公开源码和资产；前后使用同一策略。初次通用遍历未完成即停止，改用此明确范围，未产生旧证据替换。受排除的运行时不宣称已核验；冻结归档另行独立校验。

未来新LEVEL 1需回滚后重新确认目标实例/IP、当前host key、访问方式、资源与类别、绝对时间窗、操作预算及投影输出。密钥变化不得自动接受。当前只完成本地基线，不能把它写成主机现场验收。
