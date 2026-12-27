# 融e贷 V3 · 信贷工作台与可执行型 AI Agent

> 一套支持本机离线演示和 Java 后端联调的信贷管理系统。**信贷助手**可以组合查询 26 个业务接口，生成调查报告，并在经办人确认后执行产品上下架、客户档案修改、贷后跟进登记和工作台公告更新。

![frontend Vue 3](docs/images/badge-frontend.svg) ![backend Spring Boot](docs/images/badge-backend.svg) ![agent LangGraph](docs/images/badge-agent.svg) ![查询接口 26 个](docs/images/badge-queries.svg) ![执行操作 4 类](docs/images/badge-actions.svg)

---

<a name="contents"></a>

## 目录

- [一、项目简介](#overview)
- [二、试问信贷助手](#试问信贷助手)
  - [2.1 从下架指令到执行回执](#execution-demo)
  - [2.2 四类可执行操作与岗位权限](#action-permissions)
  - [2.3 查询、追问与分析](#query-examples)
- [三、系统架构](#系统架构)
- [四、信贷 Agent 工作原理](#agent-workflow)
  - [4.1 查询工具与多步规划](#query-planning)
  - [4.2 制度检索与材料核查](#rag-and-ocr)
  - [4.3 变更提案与人工确认](#action-review)
  - [4.4 事务、回执与审计](#action-receipts)
- [五、本机启动与模型配置](#本机启动)
- [六、连接 Java 后端与切换数据源](#连接后端)
- [七、工作台业务流程](#business-workflow)
- [八、代码导航](#代码导航)
- [九、测试与验证](#测试与排障)
- [十、使用边界](#limitations)
- [十一、常见问题排查](#troubleshooting)
- [十二、许可证](#license)

---

<a name="overview"></a>

## 一、项目简介

融e贷把客户建档、贷款申请、审批、模拟放款、还款和贷后跟进放在同一个工作台。本机演示使用虚构数据，可以直接体验业务流程。接入后端后，员工按岗位、部门和客户归属访问业务记录。

例如，产品经理说“把年利率超过 5% 的贷款产品全部下架”，助手会查出符合条件的在售产品，逐项列出当前状态和拟修改的状态。经办人可以取消，也可以确认后让系统提交变更，再查产品详情验证结果。

**开发与贡献**　[dq-hai](https://github.com/dq-hai) 负责项目开发，[OpenAI Codex](https://github.com/codex) 参与了信贷助手的实现、联调测试与文档编写。完整记录见 [GitHub Contributors](https://github.com/dq-hai/rongeloan-V3-agent/graphs/contributors)。

<a name="试问信贷助手"></a>

## 二、试问信贷助手

<a name="execution-demo"></a>

### 2.1 从下架指令到执行回执

在本机切换到 **产品经理** 岗位，打开 **信贷助手 → 业务操作 · 确认后执行**。选择示例会先填入输入框，可以编辑后再发送。下面的截图来自一份独立的初始演示库，使用规则模式即可复现。

| ① 发送指令，核对变更 | ② 点击「确认执行」，取得回执 |
| :---: | :---: |
| ![产品下架预览，列出小微经营贷的利率、版本、原值和新值，以及确认和取消按钮](docs/images/agent-preview.png) | ![确认后显示已执行一项和对应的请求编号](docs/images/agent-receipt.png) |

| 步骤 | 输入或点击 | 初始演示库中的结果 |
| --- | --- | --- |
| 查询 | `产品列表` | 4 款产品在售。编号 2 的“小微经营贷”年利率为 5.2% |
| 预览 | `把年利率超过 5% 的贷款产品全部下架` | 仅命中编号 2，卡片显示“在售 → 下架”。此时产品仍在售 |
| 决定 | 点击 **确认执行** 或 **取消操作** | 确认后显示“已执行 1 项”和请求编号。取消则保留原状态 |
| 回查 | `产品详情 2` | 确认后显示版本 2、在售为“否”，年利率仍为 5.2% |
| 恢复 | `上架产品 2`，核对后再次确认 | 产品重新在售。恢复操作也产生新版本，历史版本仍可追溯 |

> 发送指令只生成预览。**只有点击对应卡片的「确认执行」才会修改业务数据。** 在聊天框输入“确认执行”不会提交。已有数据可能与示例不同，操作前请核对卡片上的数据源、编号、版本和变更范围。

<a name="action-permissions"></a>

### 2.2 四类可执行操作与岗位权限

下表的编号取自随仓库提供的虚构数据。新建后端库请先查询当前账号可见的产品、客户或申请，再替换编号。助手根据当前岗位展示示例，服务端复查操作权限和数据归属。

| 对象 | 可以直接输入的指令 | 本机岗位 | 后端岗位与权限 | 执行后如何验证 |
| --- | --- | --- | --- | --- |
| 产品销售状态 | `下架产品 2` 或 `把年利率超过 5% 的贷款产品全部下架` | 产品经理 | 产品经理 · `product.write` | 查 `产品详情 2`，核对版本和在售状态 |
| 客户档案 | `把客户 KH00001 的城市改为苏州` | 初审专员 | 客户经理 · `customer.write`，限有权维护的客户 | 查 `RE260145 的客户档案`，核对所在城市 |
| 贷后跟进 | `登记跟进 RE260125：已联系客户，下次联系明天` | 贷后专员 | 贷后专员 · `collection.write`，校验客户与任务归属 | 查 `RE260125 跟进记录`，核对经办人、意见和日期 |
| 工作台公告 | `将工作台公告改为周五下午系统维护` | 产品经理 | 系统管理员 · `settings.write` | 查 `系统设置`，核对公告内容 |

- **产品**支持按编号、唯一名称或明确的年利率条件筛选。批量操作最多 20 款，已处于目标状态的产品会跳过。下架不修改存量贷款的合同条款。
- **客户**一次修改一个字段，范围为城市、职业、商户名称。可先查一笔申请的客户档案，再说“把这个客户的职业改为店主”。请核对卡片中的客户编号。
- **跟进**只适用于还款中的贷款。需要跟进内容和下次联系日期，支持“今天”“明天”“后天”及 `YYYY-MM-DD`，按上海日期校验。
- **公告**只更新工作台文本，不发送短信或外部通知。审批、驳回、放款、还款、冲正和权限调整仍由有权限的人员通过业务页面办理。

<a name="query-examples"></a>

### 2.3 查询、追问与分析

| 场景 | 可以这样问 | 助手怎样处理 |
| --- | --- | --- |
| 经营统计 | `现在一共借出去多少钱` | 分开列出累计放款本金与在贷本金余额。累计包含已结清贷款，余额不含利息 |
| 区分人数与笔数 | `一共多少笔贷款`，再问 `多少用户` | 分别按贷款笔数和客户档案数统计，可进一步问在贷人数 |
| 多轮追问 | `最近三笔贷款申请` → `第二笔是谁的` → `还缺什么材料` | 从上一轮清单定位申请，后续追问沿用关联编号 |
| 多步调查 | `查询最新一笔申请的客户档案、审批记录和还款计划` | 先确定申请，再取关联档案和账务。未放款时说明还款计划不可用 |
| 调查报告 | `请生成 RE260145 的综合调查报告` | 汇总材料、风险和制度依据，可导出 CSV、退回重查或确认已核对。确认报告不会改变审批状态 |
| 制度检索 | `经营流水缺失怎么办` → `查看原文` | 展示可访问的条款与出处。资料不足时提示补充依据 |
| 经营趋势 | `经营月报` | 展示申请笔数和申请金额趋势，支持导出。申请金额与已放款本金口径不同 |
| 记录核查 | `操作日志 #请求编号` 或 `查询回执 请求编号` | 用实际请求编号替换占位文字，按当前账号权限核对执行记录 |

展开 **查看工具调用和依据** 可以核对数据来源。自主规划模式还会列出模型建议、实际调用和未完成步骤。当前标签页可在 30 分钟内恢复申请关联，恢复后重新读取数据。最近任务保留最多 10 项，超过 24 小时不再显示。

更多示例见[操作与权限](docs/AGENT_EXECUTION.md)、[查询接口清单](docs/AGENT_READ_API.md)、[多步规划](docs/AGENT_PLANNER.md)和[对话机制](docs/AGENT_DIALOGUE.md)。

[返回目录](#contents)

<a name="系统架构"></a>

## 三、系统架构

```mermaid
flowchart TD
    UI["Vue 3 工作台 · 信贷助手"] --> Route{"选择数据源"}
    Route -->|本机演示| Local["FastAPI 本机服务"]
    Route -->|后端| Java["Spring Boot 业务服务"]
    Local --> SQLite[("SQLite 演示库")]
    Local -->|同进程调用| Shared["共享查询工具与变更提案"]
    Java -->|携带员工身份| AI["FastAPI 智能服务"]
    AI --> Shared
    AI -->|授权查询| Java
    Java --> DB[("MySQL 业务库")]
    Shared --> Planner["LangGraph 多步查询 · Qwen3"]
    Shared --> KB["制度检索 · BGE / Qdrant"]
```

<a name="agent-workflow"></a>

## 四、信贷 Agent 工作原理

<a name="query-planning"></a>

### 4.1 查询工具与多步规划

- **业务查询**由 [LangGraph 规划器](ai-service/planner.py)编排多步读取。Qwen3 从已登记的工具中选择，程序校验参数、依赖关系和调用范围。同一请求可复用已读记录。申请金额、余额、期限和版本取自业务记录或明确的计算结果。

例如，查询“最新一笔申请的客户档案、审批记录和还款计划”时，助手先取得申请编号，再从申请详情关联客户和账务。如果尚未放款，会说明原因并跳过还款计划。可展开查看模型选择和实际调用，或查阅 [26 个业务接口](docs/AGENT_READ_API.md)。

<a name="rag-and-ocr"></a>

### 4.2 制度检索与材料核查

- **制度检索**使用 [资料导入程序](ai-service/documents.py)解析文档并分段，保留文号、版本、访问范围和有效期。[检索程序](ai-service/knowledge.py)先按权限和日期过滤，指定文号时直接定位，其他问题结合关键词与 BGE 向量检索，具备重排权重时再排序。详见[模型与知识库说明](ai-service/README.md)。
- **材料核查**可读取已授权的关联附件，结合 OCR 提取信息和列出待核事项。本机演示库使用虚构记录，无法验证真实银行流水、证件真伪或外部征信。

<a name="action-review"></a>

### 4.3 变更提案与人工确认

- **业务执行**由[指令解析器](ai-service/agent_actions.py)生成限定字段的提案。启用模型后，Qwen3 辅助核对对象类别，规则从明确指令和业务记录提取参数。模型分类不符时会标明规则回退。目标有歧义时需要补充信息。

[操作卡片](v3/src/ActionCard.vue)展示服务端返回的目标、版本和新旧值。确认时只提交预览编号和决定。经办人若要更改字段或范围，应取消原预览，再提交新的指令。

<a name="action-receipts"></a>

### 4.4 事务、回执与审计

| 阶段 | 接口与行为 |
| --- | --- |
| 提问或发出指令 | `POST /api/v3/ask` 返回查询结果，或生成包含编号、有效期和变更明细的操作卡片 |
| 预览 | 服务端保存提案。本机绑定当前会话，Java 绑定当前员工。预览有效期 5 分钟 |
| 确认或取消 | `POST /api/v3/agent/actions` 只接收操作编号 `id` 和决定 `CONFIRM` / `CANCEL`。前端不能用该请求替换目标、字段或新值 |
| 执行 | 服务端复查权限、归属和版本。整批变更在一个事务内提交，任一项冲突都会回滚 |
| 留痕 | 回执包含状态、执行数量和请求编号。重复提交同一决定返回首次回执，已取消的操作不能再次确认 |
| 报告复核 | `POST /api/v3/agent/check` 只记录调查报告的核对或退回结果，与业务操作确认分开 |

预览编号标识一份待确认的计划，请求编号用于事后核对一次提交。两者用途不同。执行代码分别见 [SQLite 事务处理](v3/server/action_store.py) 和 [Java 事务处理](backend/rongedai-app/src/main/java/cn/rongedai/web/AgentActionController.java)。

[返回目录](#contents)

<a name="本机启动"></a>

## 五、本机启动与模型配置

Windows 环境准备 Python 3.12、Node.js 22 和 npm。以下 PowerShell 命令均从仓库根目录运行。首次安装需要访问依赖仓库。只运行本机演示时无需 Java、MySQL 或模型权重。

```powershell
python scripts/ops.py install
npm.cmd --prefix v3 run build
python scripts/ops.py start
```

打开 [http://127.0.0.1:5188/](http://127.0.0.1:5188/)，确认顶部显示 **本地数据**。首次启动会从 [seed.json](v3/server/seed.json) 和 [外部数据文件](v3/data/) 加载虚构记录，操作保存在本机 SQLite。以后启动会继续使用已保存的数据库。

| 常用操作 | 命令 |
| --- | --- |
| 检查依赖、权重和构建产物 | `python scripts/ops.py check` |
| 查看本机服务状态 | `python scripts/ops.py status` |
| 停止由项目脚本启动的服务 | `python scripts/ops.py stop` |
| 已安装依赖后再次启动 | `python scripts/ops.py start` |

### 可选的本机模型与制度库

基础规则模式支持查数和四类操作预览。需要 Qwen3 多步规划、BGE 语义检索和重排时，先停止本机服务，再按需下载权重和建立演示索引。

```powershell
python scripts/ops.py stop
$py = "v3/.venv/Scripts/python.exe"
& $py -m pip install --only-binary=:all: -r v3/requirements-model.txt
& $py v3/get_model.py
& $py ai-service/download_models.py
python scripts/ops.py knowledge demo
python scripts/ops.py start
```

Qwen3 权重默认位于 `v3/.runtime/qwen.gguf`，BGE 权重位于 `.local/models`。索引默认使用 `.local/qdrant`。可在助手中选择本机推理或自主规划，按每条回复显示的模型、规则标识和调用记录判断实际执行路径。权重不随源码分发。

<a name="连接后端"></a>

## 六、连接 Java 后端与切换数据源

工作台提供三种访问方式。点击右上角 **本地数据 / 后端数据**，填写接口地址后选择 **测试接口 → 保存并切换**。本地演示与后端使用独立账号、权限和数据，切换后需要重新登录。

| 网络模式 | 读取方式 | 发生故障时 |
| --- | --- | --- |
| 仅本地 | FastAPI 访问当前机器的 SQLite | 继续使用本机演示记录 |
| 仅后端 | Java 按员工身份访问 MySQL | 连接失败时提示异常，等待恢复 |
| 自动切换 | 优先连接后端 | 网络故障时，安全读取可以整页切回演示库。权限拒绝不会触发回退 |

**写入不会跨库重试。** 若确认后网络中断，请保留请求编号，恢复到原后端和原账号后查询回执。演示库不会自动上传数据，也不能接着办理后端未确认的交易。

### 启动 Java、MySQL 和 AI 服务

在本机安装步骤基础上，另备 JDK 21、Maven 3.9、MySQL 8.4。Windows 便携版 MySQL 的默认目录为 `.local/mysql-8.4.11-winx64`，也可用 `MYSQL_TEST_HOME` 指定解压目录。

```powershell
python scripts/ops.py stop
python scripts/ops.py init
python scripts/ops.py build
python scripts/ops.py start --private-db
```

1. 使用已有专用空库时，设置 `RONG_DB_URL`、`RONG_DB_USER`、`RONG_DB_PASSWORD`，将最后一条命令换成 `python scripts/ops.py start --java`。数据库迁移由 Flyway 管理，执行型助手需要 [V11 迁移](backend/rongedai-app/src/main/resources/db/migration/V11__agent_actions.sql)。
2. 浏览器仍打开 5188 工作台，后端 API 地址填写 `http://127.0.0.1:8080/api/v3`。AI 服务监听本机 8001，由 Java 调用。检查 `GET /api/v3/health` 返回的 `businessReady`，仅启动开发模式 JAR 无法办理业务。
3. 初始管理员配置见本机 `.local/deploy/.env` 的 `RONG_BOOTSTRAP_USER` 和 `RONG_BOOTSTRAP_PASSWORD`。初始化后请修改密码并妥善保管配置。管理员激活员工、分配部门和岗位后，业务人员再创建产品、客户与申请。
4. 若使用 Docker Compose，网关示例地址为 `http://127.0.0.1:8180/api/v3`。镜像、持久化、备份、监控和恢复步骤见[部署说明](docs/DEPLOYMENT.md)。

[返回目录](#contents)

<a name="business-workflow"></a>

## 七、工作台业务流程

| 业务环节 | 主要功能 |
| --- | --- |
| 产品与客户 | 管理产品版本、额度、期限和还款方式，登记客户档案、联系人和材料 |
| 申请与审批 | 草稿、授权、补件、初审、复核、退回与驳回，保留审批记录 |
| 风控与成本 | 策略试算、历史版本回放、风险提示、分期计划和年化成本试算 |
| 签约与账务 | 经人工复核后模拟放款，查看交易流水、还款计划、结清和冲正记录 |
| 贷后管理 | 到期与逾期提醒、任务分派、跟进记录和下次联系日期。通知草稿需人工处理 |
| 经营与审计 | 日报、周报、月报、趋势图、CSV 导出、操作日志和请求回执 |

工作台按岗位分工。后端还会检查本人、所在部门或全局可见范围。系统管理员拥有员工和系统配置权限，不会因此获得贷款审批权。可依照[使用手册](docs/USER_GUIDE.md)走完一笔模拟业务，或查阅[岗位权限矩阵](docs/PERMISSIONS.md)。

<a name="代码导航"></a>

## 八、代码导航

| 想了解什么 | 建议从这里读 |
| --- | --- |
| 助手如何展示操作和回执 | [Agent.vue](v3/src/Agent.vue) · [ActionCard.vue](v3/src/ActionCard.vue) |
| 本地与后端如何切换 | [network.ts](v3/src/network.ts) · [online.ts](v3/src/online.ts) |
| 本机演示如何读取、写入 | [FastAPI 入口](v3/server/main.py) · [演示库适配](v3/server/agent_bridge.py) · [SQLite 存储](v3/server/core.py) |
| 模型如何选择与组合接口 | [工作流入口](ai-service/workflows.py) · [工具目录](ai-service/planner_catalog.py) · [调用计划](ai-service/plan_builder.py) |
| Java 如何校验权限和提交事务 | [安全模块](backend/rongedai-security/) · [业务控制器](backend/rongedai-app/src/main/java/cn/rongedai/web/) · [Java 工程说明](backend/README.md) |
| 数据表怎样演进 | [数据库说明](database/SCHEMA.md) · [Flyway 迁移](backend/rongedai-app/src/main/resources/db/migration/) |
| 如何部署和维护 | [运维脚本](scripts/) · [容器配置](deploy/) · [部署与恢复](docs/DEPLOYMENT.md) |
| 系统化学习项目 | [文档目录](docs/README.md) · [JVM、事务、Agent 与部署导读](docs/learn/README.md) |

<a name="测试与排障"></a>

## 九、测试与验证

在完成依赖安装和前端构建后，可先运行本机测试。以下命令使用 PowerShell，浏览器测试还需要本机 Chrome。

```powershell
$py = "v3/.venv/Scripts/python.exe"
& $py -m pytest -q tests/test_contracts.py
$previousAgentTest = $env:RONG_AGENT_TEST
Push-Location v3
try {
    & .venv/Scripts/python.exe -m pytest -q tests/test_agent_actions.py
    $env:RONG_AGENT_TEST = "1"
    & .venv/Scripts/python.exe tests/flow.py
} finally {
    $env:RONG_AGENT_TEST = $previousAgentTest
    Pop-Location
}
```

- [本机执行测试](v3/tests/test_agent_actions.py)覆盖取消、超时、越权、参数篡改、重复确认、版本冲突和批量回滚。
- [浏览器测试](v3/tests/dialogue.cjs)覆盖查询、关联追问、预览、取消、确认及修改后的档案回查。测试服务使用临时目录和端口 5198。
- [Java 联调](tests/business_smoke.py)覆盖员工归属、跟进任务冲突、客户字段保护、产品版本和回执。准备好独立测试用 MySQL、Java 构建产物、模型和知识索引后，可执行 `python scripts/ops.py test --ai-tests`。勿将测试目录指向业务库。

<a name="limitations"></a>

## 十、使用边界

当前版本用于本机演示和隔离环境联调。资金通道为模拟实现，未接入真实支付、征信或短信渠道。请使用虚构数据。公网部署还需完成 TLS、密钥管理、审计留存和实际环境验收。V3 独立源码包不包含私有口令、运行数据库、模型权重或已安装依赖。

<a name="troubleshooting"></a>

## 十一、常见问题排查

| 遇到的问题 | 建议检查 |
| --- | --- |
| 助手里只能看到查询 | 查看当前数据源和岗位。只有具备执行权限的岗位才会显示“业务操作 · 确认后执行”。本机可切到产品经理，后端需相应权限 |
| 输入指令后没有预览 | 核对编号是否唯一、目标是否已是预期状态、利率条件是否有百分号、跟进是否针对还款中的贷款 |
| 显示规则预览 | 检查推理模式、模型文件和调用记录。规则模式无需模型，模型不可用或分类不一致时也可能使用规则 |
| 返回 401、403 或 409 | 依次对应登录失效、权限不足或状态冲突。请重新登录、核对归属，或刷新数据后重新预览 |
| 确认后连接中断 | 保存请求编号，先查原数据源的操作日志与回执，确认状态后再决定是否重新办理 |

[返回目录](#contents)

<a name="license"></a>

## 十二、许可证

本项目自有源码采用 [GNU 通用公共许可证第 3 版](LICENSE)（SPDX 标识 `GPL-3.0-only`）。第三方依赖和另行下载的模型遵循各自的许可证。

[返回目录](#contents)
