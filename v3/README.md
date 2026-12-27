# 融e贷 3.0 · 双数据源联调版

[打开信贷工作台](http://127.0.0.1:5188/)。当前版本把第一版缺少的功能整合到 V3 原有的九项导航中。顶部人像可登录，设置按钮可查看审批和预警参数。点击数据源按钮选择仅本地、自动或仅后端。首次运行使用本地库。

详见 [功能位置、外部数据文件和兼容范围](MIGRATION.md)。

## 本机使用

已准备好虚拟环境、前端构建产物、离线 OCR 与 Qwen3 权重。工作台地址为 [127.0.0.1:5188](http://127.0.0.1:5188/)。服务停止后可双击本目录的 start.cmd。关闭该终端会结束由它启动的服务。3.0 通过 HTTP 运行，请保留 2.1 的双击版用于纯静态演示。

右上角打开「信贷助手」，确认模式为「本机推理 · Qwen3 0.6B」。提问「请核查 RE260145，起草补件提示」，或先问「列出逾期未跟进清单」，再问「核查第二笔」。核对模型名称、耗时、生成 token 数、原始工具结果和引文。右上角可以切换四个模拟岗位。材料识别页可以导入 tests/example.png。所有业务及人员均虚构。请勿录入真实信贷信息。

### 已经运行的模块

- Vue 3、TypeScript、Vite，使用共享 API 客户端。工作台、审批、档案、贷后、产品、试算、策略、OCR、日志共九页。申请清单按页请求，导出当前页。单笔分派。客户档案可进入申请历史。
- FastAPI 提供同源接口、SQLite 持久化、模拟会话、版本冲突检查、请求号去重、岗位校验与操作日志。业务库在 .runtime/lab.sqlite，与 2.1 浏览器中的变更分离。首次初始化 145 条模拟记录。
- Agent 是独立 Python 模块，与业务模拟服务同进程。五个任务方向共享一份本地模型，分别处理审查、风险、贷后、统计、制度。上下文只保留关联单号和上一轮清单序号，未做长期记忆。模型先选择只读工具类别，明确的业务关键词可覆盖分类。汇总、规则、费用和余额由代码计算。模型再根据结果与手册检索片段起草建议。规则模式不访问大模型。运行异常会提示，不自动冒充模型结果。
- RAG 使用本地中文词片段加权检索，取前两条，手册有六条模拟业务说明，见 knowledge/handbook.json。没有导入完整政策库。提醒内容不能用于信贷决定。小模型可能误判工具、写错单位或给出不相关内容，内置有限的一致性检查与重试，仍需逐项核对。
- MCP 使用独立 stdio 入口，执行 `.venv\Scripts\python.exe -m server.mcp_stdio`。四个只读工具与网页助手复用数据函数，网页不经过 stdio。没有调用原版的真实管理端，也没有开放写工具。
- RapidOCR 通过 ONNX Runtime 在本机识别图片并显示置信度。只接受小于等于 5 MB 且不超过一千万像素的 PNG、JPEG。原图不入库。流水核验在初审详情内，输入 UTF-8 CSV，表头为「日期,流水号,收入,支出」，覆盖受理前 3 个完整自然月，保存的是人工核对过的摘要。
- 当前实现仅供本机单用户演示。登录入口允许自由选择岗位，签约确认和放款合并模拟。只支持整期模拟还款。掌握本机访问权的人可以模拟不同身份，禁止公开部署此模拟端。

## 在其他 Windows 机器复现

在解压目录内使用 Python 3.12、Node.js 22 和 Chrome。源码压缩包包含 dist，但不包含虚拟环境、模型、依赖目录、数据库与密钥。安装需要联网。若本机已有校验通过的模型，可将其复制到 .runtime/qwen.gguf，跳过下载。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-model.txt
.\.venv\Scripts\python.exe get_model.py
npm ci --ignore-scripts
npm run build
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 5188
```

requirements-win.lock 记录实测 Python 依赖版本。llama-cpp-python 固定 0.3.18，本机 0.3.38 预编译包有 CPU 指令兼容问题。模型为 [Qwen 官方 Qwen3-0.6B-GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/main) 的 Q8_0 版，639,446,688 字节。SHA-256 为 `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031`。get_model.py 只在显式执行时下载并校验。模型在首个本机问题时加载，使用 CPU，未使用 Ollama 或显卡。缺少权重时可明确使用规则模式。

## 测试

在 v3 目录执行。浏览器测试需要启动服务。流程和压测使用独立临时库。UI 测试会在本机演示库增加助手查询日志。

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_lab.py -q
.\.venv\Scripts\python.exe -m tests.inference
.\.venv\Scripts\python.exe tests/check_mcp.py
.\.venv\Scripts\python.exe tests/flow.py
.\.venv\Scripts\python.exe -m tests.benchmark
npm test
```

- 测试覆盖拒绝缺件提交、岗位越权、版本冲突、重复还款请求、报价与策略版本、模型错误提示拦截、模拟申请到结清、真实推理、MCP 调用、OCR 与手机布局。
- 10,000 笔临时样本，4 个并发客户端，每项 40 次。FastAPI 进程内 TestClient 实测 P50 / P95 毫秒分别为工作台 56.4 / 79.7、申请筛选 18.3 / 40.4、规则回放 41.6 / 50.7。首次样本加载 118.4 毫秒。未包含浏览器、网络、实际数据库、OCR 和推理等待。pytest 报告 Starlette 对 httpx 测试客户端的弃用提醒。
- 本机缺少 Docker，compose.yaml 只做了 YAML 解析。默认 `docker compose up --build` 仅供本机模拟，需先释放 5188 端口。默认镜像不含大模型。容器测试如需本地推理，可传构建参数 LOCAL_MODEL=1，并用只读挂载和 MODEL_PATH 指定已校验权重。Linux 二进制兼容性尚未验证。

## 后续上线

当前 API 见 [本机交互文档](http://127.0.0.1:5188/docs) 或 openapi.json。前端调用 /api/v3，真实后端接入时建议用适配层保留这个契约，禁止接口出错后回写演示数据。

| 3.0 演示接口 | 既有服务或需要增加的能力 |
|---|---|
| POST /session | 替换模拟选角，用现有 /api/v1/admin/login 和真实服务端权限、会话、机构范围 |
| GET /workspace 和 /cases | 对接产品、用户、申请与设置。增加统计时点、余额、分页、申请版本及证据索引 |
| POST /cases/{id}/events | 现有 approval 不足以覆盖所有事件，需后端确认初审与复核互斥、合同签署、渠道到账、实收核销、冲正 |
| POST /config、/quote、/replay | 核对金额精度、报价快照、历史版本与回放样本 |
| POST /ask、/ocr | 单独部署推理服务与鉴权网关，业务侧提供最小范围脱敏查询，记录调用与人工复核，明确留存周期 |

若已授权使用外部模型，可通过服务端环境变量 CHAT_ENDPOINT、CHAT_MODEL、CHAT_KEY 配置兼容 Chat Completions 的完整 HTTPS 地址、模型名和密钥。显式选择云端后问题、模拟数据与检索片段会交给该服务。本次未配置、未发送，未实测。生产前需完成数据授权、隐私与安全评估、服务端认证和角色隔离、不可篡改审计、充足的模型验证、备份恢复及实网联调。APP_ENV 设为非 demo 时模拟服务将拒绝启动。
