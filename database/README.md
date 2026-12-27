# 隔离导入与恢复

在仓库根目录运行。生产迁移脚本在 backend/rongedai-app/src/main/resources/db/migration，测试数据放在 database/seed 与 v3 目录。不要在共享数据库上运行测试。MySQL 客户端配置使用本机私有 [client] 文件指定专用主机、端口、用户名和密码，放在受限目录且不提交。以下示例假定 MYSQL_TEST_HOME 指向客户端安装目录，rd_stage 为隔离库，rd_restore 为空库。

```powershell
python database/transfer.py stage rd_stage v3/server/seed.json --home $env:MYSQL_TEST_HOME --config .local/client.cnf
python database/transfer.py backup rd_stage .local/snapshot.sql --home $env:MYSQL_TEST_HOME --config .local/client.cnf
python database/transfer.py restore rd_restore .local/snapshot.sql --home $env:MYSQL_TEST_HOME --config .local/client.cnf
```

仅接受可信来源的本机备份。导入支持 seed.json、SQLite 业务副本和独立 records 文件，按来源、类型、外部主键更新暂存表，issue 保存核对原因。未核实的历史资金不自动转为会计记录。原版 test.sql 与旧系统权限数据不直接执行。恢复要求空库且 SHA-256 匹配，失败时保留异常供排查，勿覆盖现有库。

2026-12-20 在 MySQL 8.4.11 执行 python tests/db_smoke.py，连续启动两次生产配置且同一样本导入两次。共 187 条暂存，91 条有历史放款或结清待核对。正式业务表在验证夹具插入前为空。另建隔离账务样本，以 mysqldump 导出并在新库恢复，逐行核对产品版本、申请、审批、流水、分期与暂存记录。1000.00 元放款、250.00 元回款，恢复后两种算法余额均为 750.00 元。向非空库再次恢复被拒绝。
