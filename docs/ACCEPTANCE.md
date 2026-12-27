# P10–P11 验收记录

| 路径 | 本机结果 | 依据和复测入口 |
|---|---|---|
| Maven 构建 | 7 个 JUnit 通过，1 个 Testcontainers 跳过 | scripts/build-backend.ps1 -Offline，包含金额、规则、异常及接口契约测试 |
| 容器测试代码 | 已编译，未运行 | ContainerIntegrationTest 用 mysql:8.4 启动数据库，8 线程同时提交 20 个相同事件。此主机没有 Docker 引擎，JUnit 报告 skipped=1。安装了引擎的机器执行 Maven clean verify 后检查 skipped 为 0 |
| 真实数据库 | 通过 | tests/identity_smoke.py 和 tests/business_smoke.py 在独立 MySQL 8.4.11 执行登录、权限、账户撤销、历史报价、资金冲正、事务回滚和对账。六个并发请求共用编号，只有一条客户记录 |
| Pytest | 通过 10 项 | v3 下 6 项本地业务及管理测试，tests/test_contracts.py 4 项迁移、环境、外部数据与模块检查。FastAPI TestClient 有弃用提示 |
| 前端 | Vue 类型检查、构建及 Chrome 回归通过 | v3/tests/routes.py、flow.py、ui.cjs 与 online.cjs。覆盖原导航、角色限制、变更、路径切换、超时、401、自动托底和回执核对 |
| 真实模型 | 通过 | tests/integrated_ai.py 由 Java 请求本机 Python，再以当前账号请求 Java 授权工具，另测 OCR。tests/graph_smoke.py 覆盖六类工作流、模型错误和失败恢复。问答输出受模板约束 |
| 队列和缓存 | 通过 | tests/delivery_smoke.py 以临时密码在回环启动 Windows Redis 社区版与 RabbitMQ，先断开队列再启动，重复两次投递，最终三笔统计。测试后关闭进程 |
| 性能 | 两轮各 180 个正式请求，均成功 | [采样、索引对比和限制](PERFORMANCE.md) |
| 恢复 | 通过 | tests/recovery_smoke.py 在空库完成业务流、重启回读，再备份恢复至新库，逐表核对七张业务表和登录查询。原件另行备份 |
| Docker | 仅配置验证 | Compose v5.8.1 可解析，实际容器、Nginx 转发、Prometheus 抓取及 Grafana 面板运行待具备 Docker 引擎后验证 |

## 重现

从项目根目录执行 python scripts/ops.py build --offline 和 python scripts/ops.py test --ai-tests。构建缓存、Python 虚拟环境、模型、Chrome、MySQL 和 AI 包准备步骤见 [运维手册](DEPLOYMENT.md)。首次安装需要下载依赖。支付、短信、身份核验与机构制度不在本机测试范围。

队列专项另运行 python tests/delivery_smoke.py。测试工具放在 .local/tools 下，redis 子目录内含 redis-server.exe，otp 下含 bin/erl.exe 和 erts 目录，rabbit 下含 sbin/rabbitmq-server.bat。使用 Redis-8.12.2-Windows-x64-msys2、Erlang OTP 29.2 和 RabbitMQ Server 4.4.2 的 Windows 免安装包。下载后核对发布摘要。保持仅绑定回环。不要复用生产队列、登录口令或数据目录。
