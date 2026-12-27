# 部署与恢复

## 本机模式

日常从项目根目录运行 python scripts/ops.py check 查看依赖。Windows 使用 Python 3.12、Node 22、Java 21 和 Maven 3.9。若已有项目依赖，执行 python scripts/ops.py build --offline。首次搭建则执行 python scripts/ops.py install 和 python scripts/ops.py build，需要能访问依赖仓库。模型另行准备，见 [AI 说明](../ai-service/README.md)。

| 目标 | 命令 |
|---|---|
| 生成独立密码及配置文件 | python scripts/ops.py init |
| 启动离线界面 | python scripts/ops.py start |
| 启动界面、独立 MySQL、Java 和 AI | python scripts/ops.py start --private-db |
| 使用自己准备的专用空库 | 设置 RONG_DB_URL、RONG_DB_USER、RONG_DB_PASSWORD 再运行 python scripts/ops.py start --java |
| 查看四个本机端口 | python scripts/ops.py status |
| 停止本脚本启动的进程 | python scripts/ops.py stop |
| 测试 | python scripts/ops.py test 或追加 --ai-tests |
| 重建演示检索库 | python scripts/ops.py knowledge demo |
| 导入机构审批过的文档 | python scripts/ops.py knowledge 路径/manifest.json |

私有库模式使用 Windows 免安装 MySQL 8.4，默认目录 .local/mysql-8.4.11-winx64，或设置 MYSQL_TEST_HOME。实例只监听回环随机端口，数据位于 .local/work-db。测试另用 .local/db84，测试程序共享该目录，按顺序执行。不要将这两个路径设为其他服务的数据目录。运行时 root 客户端配置 .local/deploy/work-client.cnf 仅限本机维护。若只是需要前端，双击 v3/start.cmd 也可运行。

首启生成 .local/deploy/.env，含随机口令。限制该目录的文件访问权限，妥善保存且不提交。正式服务仅在库内没有管理员时使用 RONG_BOOTSTRAP_USER 和 RONG_BOOTSTRAP_PASSWORD。完成初始化后修改管理员密码并清空引导密码。首次生成的库为空，只内置岗位和权限等基础信息。本地演示数据不自动写入。

前端地址为 [本机工作台](http://127.0.0.1:5188/)。顶部选择自动或仅后端并填写 http://127.0.0.1:8080/api/v3。个人账户可退出。后端离线可以回到本机演示，正式交易不能在离线库续办。切换前核对待确认回执，切换后重新登录。直接启动 dev 模式 JAR 没有数据库，不能受理申请。

## 容器环境

在有 Docker 引擎和 Compose 的主机运行。API 在网关后，工作台继续在每位用户电脑本机运行，避免多人共用离线库。Compose 默认只绑定回环端口。

1. 运行 python scripts/ops.py init，按实际域名调整 RONG_ALLOWED_ORIGINS，使用明确来源。服务口令建议使用生成的十六进制字符。JWT 密钥按 Base64 解码至少 32 字节。变更初始化配置不会改变已有数据库和队列密码。
2. 将已校验的向量与重排权重放在 .local/models。将已校验的 GGUF 单独放在 .local/weights/qwen.gguf。未配置模型时核查 /health，不要把文件缺失当作在线推理。
3. 执行 python scripts/ops.py compose check 检查参数，执行 python scripts/ops.py compose start 构建并启动。首次需要镜像和软件源。compose status 查看服务状态，compose stop 保留数据卷。容器方式和本机方式分别使用独立的业务库。
4. 工作台连接 http://127.0.0.1:8180/api/v3。先登录，再由管理员激活员工。Java 与 Python 共享网络命名空间，AI 仅监听回环，MySQL、Redis、RabbitMQ 和 Qdrant 不映射主机端口。
5. 正式导入文档时应将可信资料只读挂载到 AI 容器的受控路径，用容器内 python documents.py --manifest 执行导入。演示与机构资料按 scope 分开。暂不对外提供导入接口。

## 监控与排障

- [Prometheus](http://127.0.0.1:9090/targets) 检查 rong-api 抓取目标。[Grafana](http://127.0.0.1:3000/) 使用 admin 和私有配置内的 RONG_GRAFANA_PASSWORD。仪表盘显示请求速率、堆、GC、活动线程和连接等待。告警包括服务不可达、数据库超时、持续 5xx 和堆占用过高。查看 Prometheus 的 Alerts，外部邮件及短信渠道尚未配置。
- Java /internal/metrics 要求 X-Metrics-Key。JVM 和连接池通过 Micrometer 暴露。指标密钥改变后重新执行 init 以同步独立密钥文件。Nginx 只转发 /api/v3/。服务存活请看 /api/v3/health 和 /actuator/health，模型存在与加载状态请看 AI /health。
- 本机启动失败查看 .local/runtime.log，容器内查看服务标准输出。按 X-Request-ID 在操作日志输入 # 加请求编号。检查 delivery_outbox 中 sent_at 为空的记录与 attempts。消费者以事件编号去重，operation_count 只做异步统计。消息内容仅为事件标识。Redis 缓存产品目录，变更后事务内更换版本键，旧数据最长 60 秒过期。
- 401 重新登录，403 核对岗位、部门与客户归属，409 重新读取版本。写入未确认时先核对交易回执与流水。不重复扣款。数据库连接失败先核对连接串和专用用户，禁止直接在已有业务库运行初始化测试。

## 备份与恢复

本机私有库运行期间，可执行以下命令。目标恢复库须预先创建且为空。备份与摘要放在受限目录。

```powershell
python scripts/ops.py backup .local/lab-backup.sql --database rong_local --home .local/mysql-8.4.11-winx64 --config .local/deploy/work-client.cnf
python scripts/ops.py restore .local/lab-backup.sql --database rong_restored --home .local/mysql-8.4.11-winx64 --config .local/deploy/work-client.cnf
```

停止业务写入后，另行备份 RONG_FILES 原件、机构知识清单与文档、向量索引快照和密钥。SQL 备份只含数据库与附件元数据。恢复前校验摘要和来源，恢复后核对审批记录、分期、流水、客户与附件摘要，撤销旧会话，再决定是否切换连接串。脚本拒绝覆盖非空目标。tests/recovery_smoke.py 验证空库、重启、备份恢复、复查与退出。

## 上线前

当前交付为本机和隔离环境联调版。容器配置需要在实际 Docker 主机完成镜像构建、健康检查、监控抓取、告警投递及持久化验收。公网入口另需域名、TLS、密钥管理、正式审计留存、网关限流和机构审批。仅在隔离内网使用当前容器网络，跨主机连接需配置传输加密与证书校验。业务政策、银行及支付渠道、短信和真实身份核验由机构接入。资金操作全部是模拟通道。
