# P0 · 03 环境检测

2026-12-20 本机采样。通过 Get-CimInstance、Get-PSDrive、Get-NetTCPConnection、Get-Service、版本命令和隔离的推理请求验证。

| 项目 | 结果 |
|---|---|
| 设备 | Windows 11 中文家庭版，i9-14900HX，24 核 32 线程，RTX 4060 Laptop GPU |
| 内存与磁盘 | 可见内存约 31.7 GiB，采样可用 18.2 GiB。C 盘剩余 25.8 GiB，D 盘 272.9 GiB |
| Java 与构建 | Android Studio JBR 21.0.10，javac 21.0.10，IDEA 自带 Maven 3.9.11 不在 PATH |
| 前端及 Python | Node 22.18.0、npm 10.9.3，v3/.venv Python 3.12.14 |
| 数据库 | MySQL 客户端 8.0.44。mysql、MySQL80 服务运行，3306 已监听。未使用账号连接，不能推断服务端版本。目标 8.4 应用独立目录和端口验证。 |
| 端口 | 80 已占用。5173、5188、5198、5199、8080、8001、6379、5672、6333、9090、3000、443 采样时未监听。 |
| 工具缺口 | 未发现 docker、redis-server 命令。WSL 列表命令返回未安装，未启用系统组件。Redis、RabbitMQ、Qdrant 需后续配置。 |

## 本地模型复验

在 v3 目录使用虚拟环境 Python 和临时 DATA_DIR，执行 core.init() 和 agent.ask('核查 RE260145，起草补件提示','local')。本地权重经过 agent.model() 文件校验并实际推理，Qwen3-0.6B Q8_0 首次调用 4796 ms，路由生成 1 token，回答输入 314、输出 6 tokens，未被一致性检查拦截。业务工具查出缺少经营流水。上下文配置为 2048，本次只证明本地推理路径可执行，未测试 GPU 或回答准确率。

## 建设顺序

复用现有 JBR 与 Maven，依赖缓存隔离在项目内。后续以独立 MySQL 8.4 验证数据库，避免改写本机已有服务。按业务依赖引入缓存、消息和检索服务。容器部署验证需可用的容器运行时。

## P11 补充

后续在项目专用目录实测 MySQL 8.4.11、Redis Windows 社区版 8.12.2、RabbitMQ 4.4.2、Erlang 29.2 和 Qdrant 本地持久化引擎。未更改用户系统服务。Compose v5.8.1 独立工具仅执行配置检查。Docker 引擎和 WSL 未安装。当前本机常驻进程为工作台、Java、Python AI 和项目独立 MySQL。Redis 与 RabbitMQ 仅在专项测试中启用。
