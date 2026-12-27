# V1 与 V3 数据迁移口径

旧 SQL 只提供 10 张表的插入示例，未提供完整定义。V3 的 data/users.json、products.json 和 applications.json 是独立兼容夹具（4、6、5 条）。严禁按相同数字主键将其与演示库拼接。离线库使用 config.body、cases.body、events、ops。ops 密码、令牌和旧 SQL 凭据均不导入。

| 旧表与字段 | V3 数据 | 目标及转换 |
|---|---|---|
| admin_user | ops.k、body | staff 由管理员开通，原有角色只做映射参考，禁止复用模拟切岗权限 |
| system_settings | config.settings 或 workspace.settings | sys_setting 的阈值 0–1，缺失使用经确认的环境默认值 |
| user 和 user_credit_profile | config.customers、profiles、users 夹具 | customer 与 customer_detail，评分保留小数精度，空值维持未知，出生日期与从业日期按日处理 |
| loan_product | config.products、products 夹具 | product 与 product_version。minAmount、maxAmount 是元，limit 是万元需乘 10000。annual_rate、annualRate、rate 和 fee 均为百分数 |
| loan_product_repayment_method | product.method、repaymentMethods | 版本快照保存方法清单，逐笔选择。旧 SQL 含多种方法，不能截取第一项 |
| loan_application | cases.id、body | loan_case。apply_id 保留为外部单号，金额为元，期数为月。SQL interest_rate 的 0.0365 换算为 3.65%，V3 的 rate 已是百分数 |
| loan_approval_record | events 的审批动作 | approval_event 保存操作者、前后状态、意见与时间，不能仅从最终状态推测经办人 |
| repayment_plan | cases.paid 和 start | installment 按期保留本金、利息、到期日。缺少原始交易的 paid 不作为已核实回款 |
| risk_action | 客户记录、events | risk_action 独立保留历史，警告记录不能视为真实通知已送达 |

## 状态与日期

| 本机 s | V1 状态或含义 | 新状态 | 基线笔数 |
|---|---|---|---|
| 0 | 待处理、待初审 | INITIAL | 8 |
| 1 | 待补件 | SUPPLEMENT | 8 |
| 2 | 待复核 | REVIEW | 10 |
| 3 | 待签约 | CONTRACT | 6 |
| 4 | 已放款、还款中 | ACTIVE | 87 |
| 5 | 已结清 | SETTLED | 4 |
| 6 | 已驳回 | REJECTED | 22 |

合计 145 笔。V1 pending 同时表示待处理和待补件，以 status_text 区分。仅有 approved 不足以判定已放款，须核查放款时间和流水。无法确定的状态进入异常清单。种子 created、start 为相对初始化时间的毫秒偏移，SQLite 为绝对毫秒。统一转 UTC 保存，业务日按约定时区处理。未放款 start 和未核准金额允许空值，不补造时间或金额。

## 迁移限制

旧样本 APL-20231026003 为先息后本、期限 12 个月，test.sql 仅列出两期且首期含本金。必须保留原文等待核对，不可补造其余十期、已还余额或正式资金流水。演示导入限定在隔离暂存区，正式业务表由新流程写入。
