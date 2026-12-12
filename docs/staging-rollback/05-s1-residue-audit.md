# S1残留审计边界

当前ROLLBACK_RESIDUE_UNKNOWN，没有实际检查。旧base `/opt/lensflow-staging-s1-20261024`、namespace `lensflow_s1_7559cb5ce249331c`、owner `s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886`仅为历史定位，不代表回滚后存在或不存在。

在原业务安全且新LEVEL 1获批后，限定核对目录/符号链接、binary/socket/data-root、daemon、db/api/proxy、额外审计容器、pgdata/media/thumbnail_cache及批准的监听冲突。缺socket不启动daemon、不回退默认Docker。名称相同不证明归属，需实际owner/project/挂载来源对应。

工具对充分的有限输入可分类CLEAN_ROLLBACK_OBSERVED或PARTIAL_ROLLBACK_RESIDUE，输出明确OFFLINE_INPUT_ONLY_LIMITED_TO_CHECKED_SCOPE并列出未检查项；不证明所有磁盘位置绝对无残留。范围/存在性/运行状态不足时保持UNKNOWN，归属或链接异常停止。

即使发现残留，不rm、prune、down -v、删库/卷、stop或kill。是否需要清理当前未核实；确需清理时先补准确ID、当前状态、归属、数据/备份影响、日志保全、风险、回滚和时间窗，另行LEVEL 2。原R2停止旧测试容器草案不再作为默认路线。
