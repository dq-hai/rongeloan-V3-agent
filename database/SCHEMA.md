# 数据库关系与字段字典

V1 初始 24 张业务及辅助表，V3 至 V9 迁移后共 32 张。下方字典为早期结构，新增表包括 customer_revision、strategy_control、collection_task、catalog_epoch、delivery_outbox、delivery_inbox 和 operation_count。V8 为产品增加归档标记。完整结构按 [V1 至 V9 迁移目录](../backend/rongedai-app/src/main/resources/db/migration/) 顺序读取。精度、空值、检查约束和索引以 [Flyway V1](../backend/rongedai-app/src/main/resources/db/migration/V1__initial.sql) 为准。审批和账务使用外键，业务单据固定引用产品版本。客户、申请及分期记录更新需按版本号比较。资金按元保存两位小数，年利率按百分数保存六位小数。审批历史及资金流水只追加。通过渠道和流水号去重，冲正记录与原流水同单且最多一条。

```mermaid
erDiagram
    staff ||--o| password_reset : staff_id
    department |o--o{ staff : "department_id"
    staff ||--o{ staff_role : "staff_id"
    app_role ||--o{ staff_role : "role_code"
    app_role ||--o{ role_permission : "role_code"
    staff ||--o{ login_session : "staff_id"
    staff |o--o{ audit_log : "actor_id"
    staff ||--o{ customer : "owner_id"
    department ||--o{ customer : "department_id"
    customer ||--o{ customer_detail : "customer_id"
    customer ||--o{ risk_action : "customer_id"
    staff ||--o{ risk_action : "actor_id"
    product ||--o{ product_version : "product_id"
    customer ||--o{ loan_case : "customer_id"
    staff ||--o{ loan_case : "creator_id"
    product_version ||--o{ loan_case : "product_id,product_version"
    risk_strategy ||--o{ loan_case : "strategy_version"
    loan_case ||--o{ approval_event : "case_id"
    staff ||--o{ approval_event : "actor_id"
    loan_case ||--o{ risk_evaluation : "case_id"
    risk_strategy ||--o{ risk_evaluation : "strategy_version"
    loan_case ||--o{ installment : "case_id"
    loan_case ||--o{ ledger_entry : "case_id"
    staff ||--o{ ledger_entry : "actor_id"
    ledger_entry ||--o{ ledger_entry : "case_id,reversed_id"
    staff ||--o{ request_receipt : "actor_id"
    loan_case ||--o{ collection_note : "case_id"
    staff ||--o{ collection_note : "actor_id"
    staff ||--o{ stored_file : "owner_id"
    loan_case ||--o{ stored_file : "case_id"
    stored_file ||--o{ knowledge_document : "file_id"
```

## 字段索引

| 表 | 字段 |
|---|---|
| password_reset | staff_id、token_hash、expires_at |
| department | id、name |
| staff | id、username、display_name、password_hash、department_id、status、auth_version、failed_attempts、locked_until、created_at |
| app_role | code、name、data_scope |
| staff_role | staff_id、role_code |
| role_permission | role_code、permission_code |
| login_session | id、staff_id、refresh_hash、expires_at、revoked_at |
| audit_log | id、actor_id、request_id、action、target_id、result、details、created_at |
| sys_setting | setting_key、payload、version |
| customer | id、code、name、owner_id、department_id、frozen、watch、version、created_at |
| customer_detail | customer_id、profile、birth_date、employed_date |
| risk_action | id、customer_id、actor_id、action、note、created_at |
| product | id、code、active、version |
| product_version | product_id、version、name、rate_pct、fee_pct、min_amount、max_amount、min_term、max_term、terms |
| risk_strategy | version、rules、status、created_at |
| loan_case | id、customer_id、product_id、product_version、strategy_version、creator_id、state、amount、term_months、approved_amount、approved_term、repayment_method、details、version、funded_at、created_at |
| approval_event | id、case_id、actor_id、from_state、to_state、action、note、created_at |
| risk_evaluation | id、case_id、strategy_version、evidence、created_at |
| installment | case_id、period_no、due_date、principal、interest、paid_principal、paid_interest、version |
| ledger_entry | id、case_id、channel、reference_no、kind、amount、reversed_id、actor_id、created_at |
| request_receipt | actor_id、request_id、payload_hash、result、created_at |
| collection_note | id、case_id、actor_id、note、next_contact、created_at |
| stored_file | id、owner_id、case_id、object_key、content_type、bytes_size、sha256 |
| knowledge_document | code、version、file_id、title、status、access_scope |
| import_stage | source_id、record_type、external_id、payload、issue |

配置表 sys_setting 和隔离暂存区 import_stage 独立使用。暂存记录不会触发业务入账。请求回执按员工与请求号共同唯一，请求内容摘要不匹配时须拒绝。申请队列、客户归属、到期日、操作日志和回访日期建立查询索引。
