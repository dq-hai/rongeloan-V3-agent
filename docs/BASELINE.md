# 开工基线 · P0 任务 01

Git 起点 76c92c8。下列文件已有未提交修改，共增加 56 行、删除 34 行。特别保留还款方式单选和详情展示逻辑。核对时使用原文件字节的 SHA-256。

| 文件 | 摘要 |
| --- | --- |
| 2-贷款产品/add-product.html | e4832c1d6a1d402e2577a8b7e659ce82071f6a6f449c11ddb711178e75b0358f |
| 2-贷款产品/edit-product.html | 89dba10c98b688a0f9aeba4761d2f1f6fa6c9a708ecb11084f2817171589f8b4 |
| 2-贷款产品/product-detail.html | abd0515ded02258110124033505fed12bb3364834a60f5aba746fbd0fdde88a9 |
| 2-贷款产品/贷款产品.html | 2702c7b645dd252dafb46e98618f74ef8415085411ee1ec37e84bc09be01beb0 |

## 版本与数据归属

- V1 由根目录 index.html、七个编号目录、api-client.js 和 api-test.html 组成。默认远端地址可覆盖。本次不连接原远端。mcp-server 为旧系统工具，.mcp.json 为本机私有配置，不复制进交付包。
- test.sql 只含初始化样例，涉及 10 张表，包括 admin_user, system_settings, user, user_credit_profile, loan_product, loan_product_repayment_method, loan_application, loan_approval_record, repayment_plan, risk_action。文档引用的 init.sql 在当前仓库缺失。脚本包含演示凭据，不直接导入现有实例。
- V2 是独立静态应用，model.js 构造样例，agent-engine.js 按规则核查。浏览器本地存储独立于 V3。保留源码和测试。
- V3 的 src/Shell.vue 启动，src/network.ts 选择路径，src/legacy.ts 转换 V1 数据，src/App.vue 提供九个入口。server/main.py 及 operations.py 为本机演示接口，core.py 使用 .runtime/lab.sqlite。compose.yaml 映射回环地址，仅为演示。
- server/seed.json 包含 145 笔申请、36 位客户和 4 个产品。data 下的 profiles、catalog、workspace 用于演示扩展。users、applications、products 为旧服务测试夹具，endpoints 是接口模板。knowledge/handbook.json 用于检索。
- v2、v3、assignment_data、outputs、docs 等目录尚未由当前 Git 提交覆盖。保留原始内容，另建 backend。排除生成物、运行凭据和本机环境，独立备份运行数据。禁止用 Git 还原覆盖上述工作区文件。
