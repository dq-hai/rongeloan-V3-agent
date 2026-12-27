# 正式服务业务接口

根路径 /api/v3，登录参考 [后端说明](../backend/README.md)。每个写操作使用一个新的 X-Request-ID。请求重发时沿用原编号和完全一致的输入，数据库用员工编号与请求编号确定回执，拒绝内容不同的重复请求。版本冲突返回 HTTP 409。

| 接口与权限 | 行为 |
| --- | --- |
| POST /customers，PUT /customers/{id} | 客户经理维护档案，编辑提交上次读取的 version。联系人手机在响应中仅显示末四位。 |
| GET /customers，GET /customers/{id} | 客户列表和详情按岗位限制查询范围。可按 q 和 page 检索。 |
| POST /customers/{id}/materials | 客户经理用 multipart 的 file 上传 PDF、PNG 或 JPEG，可带 caseId。上限 5 MiB。文件放在 RONG_FILES 指定的本机目录，正式部署应另配文件扫描和备份。 |
| GET /customers/{id}/materials/{fileId} | 仅授权员工可下载附件，校验摘要。 |
| POST /products，PUT /products/{id} | 产品经理维护上下架、年利率、一次性费用、年龄、期限、分类和还款方法。每次修改生成一个版本。 |
| GET /products/{id}?version=1 | 查看指定版本，省略 version 读取现行版本。 |
| POST /cases | 客户经理创建申请。draft 为 true 时保留草稿。 |
| POST /cases/{id}/events | 提交、撤销、补件、补齐、分派、流水核验、提交复核、退回、驳回、复核通过。每次成功写入提升版本号并保存历史。 |
| GET /cases/{id} | 返回历史产品、申请金额与期限、核准值和处理记录。 |
| PUT /settings | 系统管理员设置审批开关、信用预警阈值、公告和分页。初始化关闭审批。 |
| POST /quote | 试算本金、利息、逐期计划和估算年化费用。年化使用现金流近似求解，不参与入账。费用按本金百分比一次算出，利息按月计算并按分四舍五入。 |

## 风控核查

授权风控岗位以 POST /risk/strategies 保存新版本，以 GET /risk/strategies/{version}/replay 对照当前生效版，以 POST /risk/strategies/{version}/publish 携带 previous 和 confirm 发布。规则支持 AMOUNT、MONTHS、BURDEN_PCT、DEBT、INCOME、OTHER_OPEN、WATCH，金额为元，偿付比为百分数。支持比较 LT、LE、EQ、GE、GT。分值是命中规则所配置的分值之和，只用于人工核查。已结清和已驳回样本可用于历史回放，草稿和撤销记录排除。

POST /risk/cases/{id}/evaluate 用现行规则重新核查，GET /risk/cases/{id} 读取报告。POST /risk/customers/{id} 支持 FREEZE、UNFREEZE、WATCH、UNWATCH 及 REVIEW。每次都需要客户版本号和备注，复核动作还要求同一客户的核查记录编号。业务示例见 [真实 MySQL 回归](../tests/business_smoke.py)。

## 模拟资金与贷后

所有资金流水的 channel 固定为 mock。仅凭测试接口无法划转真实资金。以申请号代替下方的 {id}，金额单位为元。写入均要求版本和确认信息。

| 接口 | 用途 |
|---|---|
| POST /finance/{id}/request | 复核岗确认模拟签约并提出放款申请 |
| POST /finance/{id}/disburse | 财务岗按历史产品和核准值建分期计划并登记放款，禁止申请人与复核放款人相同 |
| POST /finance/{id}/repay | 按到期顺序逐期分配，先本期利息再本金。支持部分还款 |
| POST /finance/{id}/settle | 校验提交金额等于所有剩余分期的本金与利息之和，模拟合同暂不减免未来利息。不含试算中单列的一次性费用 |
| POST /finance/{id}/reverse | 指定 reverseId，按最近一笔未冲正回款的分期快照恢复，追加冲正流水。放款不走该回款冲正接口 |
| GET /finance/{id} | 查询分期、流水、净回款、剩余本金、剩余总额及对账结果 |
| GET /collections | 按业务日计算逾期天数与金额，列出未来七天到期、到期未付或需要跟进的记录 |
| POST /collections/{id} | 业务管理员以 assignee 分派任务，贷后员工填写跟进记录、下次跟进日和承诺回款日 |
| GET /collections/{id} | 查看历史跟进记录，跟进不能改变欠款金额 |

正式渠道、结清优惠、费用扣收、冲正规则及到账时间都需单独确认。这里的日期使用上海时区，自然月按起始日计算，遇短月取月末。

## 工作台与配套接口

| 方法与路径 | 输入和结果 |
|---|---|
| GET /health | status、mode、requiresAuth、businessReady。数据库未配置时不能进入正式工作区。 |
| GET /desk?offset=0 | 每批至多 200 条客户概要和 200 条贷款概要，按岗位和数据范围查询。 |
| GET /desk/logs | 参数 q、page、size、requestId。普通岗位查本人记录，管理员与审计查全局。界面用 # 前缀进行请求号精确匹配。 |
| GET /receipts/{requestId} | 只查本人有回执的业务请求。返回持久化结果，404 仍需进一步核对。账号操作用审计日志另行查证。 |
| DELETE /products/{id}?version=1 | 仅产品经理可归档未关联申请的产品，历史版本保留。 |
| GET /risk/active，POST /risk/preview | 风控专员查看当前版本、在不写入的情况下对照候选规则。 |
| POST /ask | text 为问题，ref、prior、mode 可选。工作流只能调用授权的读取工具。 |
| POST /ocr | multipart 上传 file，返回可校对的识别行和置信度。 |
| GET /reports/summary | 按授权范围读取申请统计和待办编号。 |
| POST /identity/admin/login | username、password 换取 token、refreshToken、expiresIn 和 user。 |
| POST /identity/refresh、/identity/logout | 刷新提交 refreshToken，退出携带 Bearer 访问令牌。 |
| POST /identity/auth/register | name、password，返回待激活员工账号。 |
| POST /identity/auth/reset-password、/identity/auth/change-password | 重置使用 token 和 newPassword，修改使用 oldPassword 和 newPassword。 |
| GET /staff、/staff/options，PUT /staff/{id} | 查询员工与可选岗位，提交 departmentId、role 和 status。 |
| POST /staff/departments、/staff/{id}/revoke、/staff/{id}/reset-token | 新建部门、撤销会话、发放一次性重置码。 |

本地 Swagger 调试可在专用开发数据库下启用 dev,db，生产环境始终关闭。完整的成功和异常样例见 tests/identity_smoke.py 与 tests/business_smoke.py。
