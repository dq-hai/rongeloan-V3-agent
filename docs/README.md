# 融e贷 V3 开发与交付目录

| 需要了解 | 文档 |
|---|---|
| 信贷助手执行操作 | [四类操作、授权范围、预览确认和回执](AGENT_EXECUTION.md) · [图文演示](../README.md#试问信贷助手) |
| 模型自主规划 | [任务表、使用方法和验证结果](AGENT_PLANNER.md) |
| 信贷助手业务数据查询 | [接口、权限与使用示例](AGENT_READ_API.md) |
| 对话与检索升级 | [使用示例与验收](AGENT_DIALOGUE.md) |
| 第二轮助手升级 | [任务书](AGENT_PLAN.md) · [进度](AGENT_PROGRESS.md) · [操作与验收](AGENT_ACCEPTANCE.md) |
| 从哪里进入、如何切换网络 | [使用手册](USER_GUIDE.md) |
| 如何启动、准备环境和恢复数据 | [部署与恢复](DEPLOYMENT.md) · [环境实测](ENVIRONMENT.md) |
| 当前进度和验证证据 | [开发任务书](DEVELOPMENT_PLAN.md) · [逐项进度](PROGRESS.md) |
| 从 V1 保留了哪些操作 | [功能对照](FEATURE_MATRIX.md) · [原版基线](BASELINE.md) · [基线回归](REGRESSION.md) |
| 当前测试范围、性能和局限 | [验收记录](ACCEPTANCE.md) · [性能报告](PERFORMANCE.md) |
| 接口、岗位和数据库 | [接口说明](BUSINESS_API.md) · [权限](PERMISSIONS.md) · [数据库](../database/SCHEMA.md) |
| 后端与智能服务 | [Java 工程](../backend/README.md) · [模型和检索](../ai-service/README.md) |
| 学习 JVM、事务、Agent 与部署 | [22 篇代码导读和练习](learn/README.md) |

## 结构和执行顺序

浏览器运行 v3/src，网络选择由 network.ts 管理。离线模式访问 v3/server，使用 v3/data 的 JSON 和独立 SQLite。正式模式走 online.ts，进入 backend 中的 Spring Boot 应用。鉴权在 rongedai-security，业务接口在 rongedai-app，金额与规则计算分别在 finance 和 risk。MySQL 保存账户、合同、分期、审计和回执，附件原件保存在单独目录。可选的 Redis 保存产品目录，RabbitMQ 异步统计业务操作。

AI 由 ai-service 单独运行。Java 接受问题和 OCR 上传，Python 通过受控工具回查授权数据。知识库按文档版本、有效期和访问范围检索，结果可追溯到来源。助手无法执行审批与资金写入。本机私有模式使用持久化的 Qdrant 本地引擎。容器模式配置了独立向量服务。

工作区中的 Word 和 PDF 保留开工前计划。日常变更记录在 Markdown。源码包包含开发所需的配置模板与演示夹具。模型、依赖缓存、私有库、原件、真实口令和本机运行日志均单独保管。
