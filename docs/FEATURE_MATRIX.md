# P0 · 02 功能对照与验收矩阵

以 API_DOC.md、v3/data/endpoints.json、v3/src/legacy.ts、admin/store.ts 和 MIGRATION.md 为依据。下表为静态核查和待执行用例，旧服务前缀 /api/v1，本机服务前缀 /api/v3。路径中的 ID 是测试模板。旧系统 /login 为备用登录入口。下表列出 P0 基线。P9 正式服务结果见下方复查表。

|编号与能力|旧接口|V3 入口|本机接口|差异与待补|验收动作|
|---|---|---|---|---|---|
|01 管理员登录|POST /admin/login|头像登录|identity/admin/login|模拟身份需替换为服务端会话|错密拒绝，登录后刷新并退出|
|02 注册管理员账号|POST /auth/register|头像注册|identity/auth/register|正式注册不能自行授予管理权限|重复账号拒绝，未开通账号不可审批|
|03 忘记密码（重置密码）|POST /auth/reset-password|找回密码|identity/auth/reset-password|演示身份核验不直接上线|错误凭证不得重置，重置后旧会话失效|
|04 修改密码（已登录）|POST /auth/change-password|账号设置|identity/auth/change-password|增加会话撤销|旧密码失效，新密码可用|
|05 获取用户档案列表|GET /user/list|客户档案|workspace|模拟评分需替换为授权数据|组合筛选、分页、导出并比对|
|06 获取用户详情|GET /user/10001|客户详情|workspace、cases|限制跨部门读取|查看评分、职业、历史并验证越权拒绝|
|07 提交风控操作|POST /user/10001/risk-action|档案风控|manage|警告和支付密码重置仅留申请记录|冻结后无法申请，解冻后恢复并留痕|
|08 用户数据录入|POST /user/data-input|新增客户|manage|旧接口偏向用户自填，正式端需区分代录权限|校验日期和评分，重复客户提示|
|09 获取贷款申请列表|GET /loan/applications|申请审批|cases|旧状态需映射至多级流程|按名称、状态、产品组合过滤|
|10 提交贷款审批结果|POST /loan/applications/APL-20231024001/approval|申请处理|cases/{cid}/events|旧接口为单次审批，V3 含双岗|补件、退回、调额、拒绝理由均留痕|
|11 提交贷款申请|POST /loan/apply|新建申请|cases|旧用户端与员工代办需分权|冻结客户拒绝，正常客户生成唯一编号|
|12 获取贷款产品列表|GET /loan/products|产品中心|workspace|新旧字段与单位需映射|分类过滤并核对上下架状态|
|13 获取贷款产品详情|GET /loan/products/1|产品详情|workspace、analysis|核准条件及卖点须保留|联查申请、打印、分享、导出|
|14 新增贷款产品|POST /loan/products|新增及复制|config|旧版还款方式单选，新增先息后本|保存后回读唯一还款方式|
|15 编辑贷款产品|PUT /loan/products/1|编辑产品|config|正式版需持久化版本|调价后历史申请报价不变|
|16 修改贷款产品状态|PATCH /loan/products/1/status|切换状态|config|需产品岗位权限|下架后新申请不可选，历史仍可查|
|17 获取全局设置|GET /settings|顶部设置|workspace|旧后端公告保存在浏览器|刷新核对开关、分页和阈值|
|18 保存全局设置|PUT /settings|保存设置|manage|正式版应服务端保存并处理并发|非法阈值拒绝，停审后禁止审批|

## 跨页面动作

| 原操作 | V3 位置与用例 |
|---|---|
| 首页及数据大盘 | 信贷工作台进入经营分析，核对累计金额、产品趋势、审批与信用分布，快捷入口应正确过滤。 |
| 账号与偏好 | 头像查看资料和登录记录，测试记住用户名、清缓存、退出，正式版禁止自选角色。 |
| 接口测试 | 数据源面板选择兼容路径并核对 18 个模板。仅在独立夹具中测试写请求。 |
| 客户及审批联查 | 客户详情跳到申请，贷后按客户核对余额，审批时能查看历史。 |
| 日志及设置 | 操作日志按对象和员工过滤并导出。策略实验室修改预警后对照配置变更记录。 |
| V3 增量能力 | 成本试算、材料识别、贷后、Agent 与回放保留。旧服务无相应能力时提示，禁止拼接本地记录。 |

以原始 SQL 和正式服务规则为准复核字段，特别注意金额元与万元、利率百分数与 0–1 信用阈值的区别。

## P9 · 41 按功能复查

本机演示、旧版兼容和正式服务继续使用九个相同入口。Java 端以 /api/v3 为根路径。测试范围分别记录，部分写入用 HTTP 集成测试验收。

| 编号 | 正式操作和约束 | 测试 |
|---|---|---|
| 01–04 | identity 下注册、激活、登录、重置、改密与退出。重置码由管理员发放，注册后待审核。头像内管理员工与部门。 | identity_smoke.py、online.cjs |
| 05–06 | desk 按账号、部门与权限返回客户概要。customers/{id} 提供详情、评分、历史版本、附件列表和脱敏联系方式。 | business_smoke.py、online.cjs、routes.cjs |
| 07 | risk/customers/{id} 冻结、解冻、观察、取消观察及人工复核。警告和支付密码重置只登记请求，不发送通知、不改支付凭据。 | business_smoke.py、routes.cjs |
| 08 | 客户经理通过 customers 代录，校验日期与评分。重复提交按请求编号去重，同名客户允许共存。 | business_smoke.py、routes.cjs |
| 09–11 | desk 筛选，cases 创建、存草稿和提交，events 补件、退回与复核。签约和模拟放款分开办理。 | business_smoke.py、flow.cjs、online.cjs |
| 12–16 | products 增改查、复制、上下架，保留产品历史版本，支持先息后本。删除对未关联产品执行归档。复用详情、分享、打印、导出与统计。 | business_smoke.py、routes.cjs、online.cjs |
| 17–18 | settings 按版本更新审批开关、预警阈值、公告和分页。系统管理员可改，普通岗位只读。 | business_smoke.py、routes.cjs |

数据源面板保留 V1 兼容测试台。Java 文档用开发环境 Swagger，生产环境关闭。没有向线上旧系统发送写入。浏览器对旧版和离线版使用独立临时夹具。正式列表每批取 200 条授权概要后在浏览器汇总，部门规模扩大后需另做服务端聚合压测。
