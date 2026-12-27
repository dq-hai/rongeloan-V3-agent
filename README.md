# 融e贷 V3 · 智能信贷工作台

工作台将贷款申请、客户档案、审批、放款、还款和贷后跟进串联起来。信贷 Agent 可按员工权限组合查询 26 个接口，展示调用过程和依据。经办人核对预览并确认后，助手可执行产品上下架、客户档案修改、贷后跟进登记和工作台公告更新。审批和放款仍由人工办理。

## 试用执行功能

在本机演示库切换到产品经理，打开“信贷助手”，输入“把年利率超过 5% 的贷款产品全部下架”。核对清单后，选择“取消操作”或“确认执行”。初始演示数据中有一款产品符合该条件。确认将修改当前数据源，重复确认只返回原回执。详见[执行任务书、权限和示例](docs/AGENT_EXECUTION.md)。

## 运行方式

- **本机演示** 使用 Vue 3、FastAPI 与 SQLite。首次启动从外部 JSON 文件加载虚构数据，支持规则查数。按下文准备模型后可使用本机推理。
- **后端联调** 使用 Spring Boot 与 MySQL。AI 服务按当前账号权限查询业务数据。自动模式下可回到本机演示库，正式交易不能在演示库中续办。

## 从源码启动

在 Windows 上准备 Python 3.12、Node.js 22 和 npm。首次安装依赖需要联网。以下命令均在仓库根目录的 PowerShell 执行。

```powershell
python scripts/ops.py install
npm.cmd --prefix v3 run build
python scripts/ops.py start
```

打开 [本机工作台](http://127.0.0.1:5188/)。使用 `python scripts/ops.py stop` 停止本项目启动的服务。

### 启用本地模型和制度检索

停止服务后运行以下命令。Qwen3 用于工具选择和计划调整，BGE 用于语义匹配与制度检索。模型权重按需下载，首次下载需要联网。

```powershell
$py = "v3/.venv/Scripts/python.exe"
& $py -m pip install --only-binary=:all: -r v3/requirements-model.txt
& $py v3/get_model.py
& $py ai-service/download_models.py
python scripts/ops.py knowledge demo
python scripts/ops.py start
```

### 启动 Java 后端

另备 JDK 21、Maven 3.9 和独立 MySQL 8.4 环境。按[部署说明](docs/DEPLOYMENT.md)配置便携 MySQL 目录或专用空库。停止已有的本机演示服务后，使用便携库时运行以下命令。

```powershell
python scripts/ops.py init
python scripts/ops.py build
python scripts/ops.py start --private-db
```

## 试问信贷助手

| 问题 | 数据口径与处理 |
|---|---|
| 一共借出去多少钱？ | 区分累计放款本金和在贷本金余额 |
| 有多少笔贷款，多少位客户？ | 区分贷款笔数和客户档案人数 |
| 看最新一笔申请的客户档案、审批记录和还款计划 | 按申请编号关联客户，未放款时说明原因 |
| 那第二笔缺哪些材料？ | 先查最近几笔申请，再按序号追问 |

## 代码导航

| 目录 | 内容 |
|---|---|
| [v3/src](v3/src/) | Vue 3 与 TypeScript 工作台、数据源切换和助手界面 |
| [v3/server](v3/server/) | 本机 API、演示数据库、只读 MCP 服务、助手预览和事务执行 |
| [backend](backend/) | Spring Boot 多模块业务服务、权限、账务、审计和数据库迁移 |
| [ai-service](ai-service/) | LangGraph 规划、26 个只读工具、变更提案、BGE、Qdrant、OCR 与统计查询 |
| [database](database/) | 数据结构、导入、备份与恢复 |
| [deploy](deploy/) 和 [scripts](scripts/) | 容器配置、部署、模型与运维脚本 |
| [tests](tests/) 和 [v3/tests](v3/tests/) | 接口契约、业务联调、规划器和浏览器测试 |
| [docs](docs/README.md) | 使用手册、架构、验收和开发指南 |

参阅[助手规划与统计](docs/AGENT_PLANNER.md)、[只读接口清单](docs/AGENT_READ_API.md)和[AI 环境说明](ai-service/README.md)。

## 使用边界

仓库不含登录凭据、运行数据库、模型权重或已安装的依赖。演示环境仅用于虚构数据，请勿接入真实客户资料。模型可能误判意图，业务数字和材料需结合原始记录人工核对。

## 许可证

本项目自有源码采用 [GNU 通用公共许可证第 3 版](LICENSE)（SPDX 标识 `GPL-3.0-only`）。第三方依赖和另行下载的模型遵循各自的许可证。
