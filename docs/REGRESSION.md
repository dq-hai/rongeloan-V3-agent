# P0 · 04 基线回归

## 恢复验证

本机 .local/rong_p0/source.zip 保存 V1、MCP、V2、V3、assignment_data 与根目录源码。解压到临时目录后 138 个文件逐字节比对通过。SQLite 使用只读源的 backup API 复制至 .local/rong_p0/lab.sqlite，integrity_check 返回 ok，145 笔。摘要见同目录 sha256.txt。恢复时先在新目录解压、核对摘要，设置 DATA_DIR 指向独立数据库副本。备份属于本机私有资料，禁止打入分发包。

排除 .mcp.json、环境凭据、日志、浏览器存储、依赖目录、模型权重、构建产物与已有输出归档。重新安装依赖及准备模型后才能完整复现。Git 忽略 .local 和 V3 运行目录。

## 测试结果

在 v3 下执行，浏览器用本机 Chrome 和隔离的临时数据库，不接入线上服务。

| 命令或入口 | 结果 |
| --- | --- |
| npm.cmd run build | 类型检查通过，Vite 构建通过，1672 个模块 |
| .venv/Scripts/python.exe -m pytest -p no:cacheprovider -q | 6 项通过。Starlette TestClient 提示 httpx 兼容弃用警告 |
| tests/routes.py | 统一导航、产品、客户、登录、V1 适配、写入丢失、断网回退和恢复通过 |
| tests/flow.py | 补件、初审、复核、模拟放款和两期还款结清通过 |
| node tests/ui.cjs | 复用 flow.py 的隔离启动方式，TEST_URL 指向 5198。Chrome 桌面、移动布局、OCR、试算和本地 Qwen3 通过 |
| V2 node --test local-server.test.cjs | 6 项通过 |
| V2 agent.test.cjs | 直接运行缺少 playwright 包。仅在该次 Node 进程内将 require 映射至 v3/node_modules/playwright-core，实测离线助手、翻页、角色重置和模拟规划降级通过。V2 独立运行仍需安装 playwright。 |

这些结果仅覆盖已有演示和测试夹具，不代表正式 Java 服务通过验收。
