# H02授权过期：本地拒绝与仅时间续期

2026-10-31。诊断只读取本地证据并调用纯授权校验，没有执行SSH或修改授权。

## 实测结果

- 原H02授权：08:04:27 UTC签发，11:58:44 UTC到期，即北京时间16:04:27签发、**19:58:44到期**。
- 用户报告ABSOLUTE_UTC_FOUR_HOUR_H_WINDOW_REQUIRED后，两套时钟核对为13:27:35 UTC／21:27:35北京时间；本地UTC与时钟工具一致。
- 原grant在当前时间已过期。纯authorize调用复现同一拒绝；记录 `evidence/remote-deploy-02/expiry-review-01.json`。
- H02的deploy-start/result与watch-start/result四个记账文件全部不存在。authorize在创建start标记、启动SSH之前运行；因此本次本地拒绝**没有消耗H02连接预算**，仍是部署1次、成功后观察1次。
- plan仍为 `2ae755b82f4d6783658c7e05e7a0a2f8327d1a7828fdcd372b2db0c3e5e5e39e`；本机重新复核产品、工具、归档、入口及范围SHA一致，没有更改封存源文件。

## 窗口尾部提示

run-approved-deploy-02.cmd在Python退出后固定打印“Do not retry this consumed connection budget”，没有区分本地授权拒绝与真实连接启动。因此这句固定提示不代表本次预算已经消耗，应以执行器记账文件和执行顺序为准。

当前入口SHA被已批准计划封存，不能为了修改提示而静默更改入口并继续使用原plan。此次先准确记录并澄清实际状态，保留封存代码。后续工具版本应按真实start/result区分提示。

## 最小继续方式（尚待明确答复）

仅为**同一个H02封存计划、同一namespace和原范围**取得新的最长4小时授权窗口，不增加连接次数，不变更远端对象或业务测试边界。原[24审批范围](24-remote-deployment-approval-02.md)继续适用，共享MySQL、其他项目、原网站/邮件、CDN/DNS/安全组/云资源写入仍排除。

明确答复后才保留过期grant/答复引用/receipt为历史文件，再写入带新答复引用和绝对UTC起止的新active grant。原start/result记账不删除、不重置；续期前再次确认它们不存在。若期间出现连接记账则停止，不能按“尚未使用”续期。

本文件不是续期批准。诊断时未延长原grant、未连接ECS，仍等待新的时间授权答复。

## 后续：用户明确续期及安装记录

用户随后明确选择“按原H02计划重新授权4小时”，引用 `current-chat:user-reply:call_f5c3bdf335a44459be5079c078f1bd4f:question0`。按最长4小时并预留1分钟保守余量，新的绝对期限为 **2026-10-31 17:30:45.665768 UTC，即11月1日01:30:45北京时间**。

原grant、答复引用、receipt已分别保存为grant-expired-01.json、approval-reference-expired-01.txt、approval-receipt-expired-01.json，并核对SHA一致。新active grant绑定同一个plan SHA及本次答复引用；各一部署/成功后观察预算不增加，scope、namespace、代码与封存入口均未改变。

安装后纯authorize复核通过；安装时四个start/result记账仍不存在，没有启动SSH。用户已获通知使用同一个-02入口在本机无回显输入密码。后续实际连接以新start/result为准，不能把本次续期安装当成已部署。

后续用户实际启动，H02在21:33北京时间完成一次7.234秒连接，因GUARD_FOREIGN_DOCKER_UNIT于根目录创建前停止。**此时H02部署预算已经消耗**，与此前过期本地拒绝时的零使用状态不同；完整结果见[26](26-h02-foreign-unit-stop.md)。不复用观察阶段或自动重连。
