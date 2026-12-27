# 岗位与权限矩阵

由 Flyway V2 初始化，V7 增加签约申请和贷后分派。角色范围按对应权限分别核验。

| 岗位 | 编码 | 范围 | 权限 |
|---|---|---|---|
| 系统管理员 | ADMIN | ALL | staff.manage, audit.read, settings.write |
| 业务管理员 | MANAGER | DEPARTMENT | report.read, customer.read, case.read, collection.assign |
| 客户经理 | ACCOUNT | SELF | customer.write, customer.read, case.create, case.read |
| 初审专员 | INITIAL | DEPARTMENT | customer.read, case.initial, case.read |
| 复核主管 | REVIEW | DEPARTMENT | customer.read, case.review, case.read, finance.request |
| 风控专员 | RISK | DEPARTMENT | strategy.write, customer.read, risk.write, case.read |
| 贷后专员 | POST | DEPARTMENT | customer.read, collection.write, case.read |
| 财务专员 | FINANCE | DEPARTMENT | finance.write, case.read |
| 审计人员 | AUDIT | ALL | audit.read, report.read, case.read |
| 产品经理 | PRODUCT | ALL | product.write |

SELF 要求当前员工为客户负责人且部门一致。DEPARTMENT 要求客户与经办人同部门。ALL 限于该岗位已有权限。系统管理员不自动获得信贷审批权限。每次请求回查账号、会话和当前岗位，拒绝信任请求体中自报的权限。员工岗位变更即撤销原会话。

GET /api/v3/audit 支持按 requestId 过滤，管理员和审计人员可用。GET /api/v3/identity/logs 仅当前员工可见。业务层在申请流转事务中执行独立复核校验，排除申请创建人与初审经办人。
