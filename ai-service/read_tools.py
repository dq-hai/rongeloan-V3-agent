"""Deterministic data queries. Only application-owned GET paths reach the API."""
from datetime import datetime,timezone,timedelta
import re
from urllib.parse import urlencode
from dialogue import result,STATES,IDENTIFIER

SIZE=10

class Unavailable(Exception):
    """The local demo has no equivalent records."""

def time_label(value):
    if isinstance(value,(float,int)):
        return datetime.fromtimestamp(value/1000,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    return str(value or '—').replace('T',' ')[:19]

def show(value):
    if isinstance(value,bool):return '是' if value else '否'
    if value is None or value=='':return '—'
    if isinstance(value,list):return '、'.join(map(str,value)) or '无'
    return str(value)

def select(row,mapping):
    return {title:show(row.get(k)) for k,title in mapping.items()}

def summary(title,facts,ref='',**extra):
    return dict(result(title+'，请核对下方记录。','data',ref,[ref] if ref else [],facts),
                title=title,**extra)

def table(title,columns,rows,page,*,paged=False,more=None,ref='',ids=False,facts=None,**extra):
    # Some endpoints return their own pages, others return a bounded history.
    if not paged:
        more=len(rows)>page*SIZE
        rows=rows[(page-1)*SIZE:page*SIZE]
    data=[[show(col) for col in row] for row in rows]
    out=summary(title,facts or {},ref,**extra)
    out.update(columns=columns.split(),rows=data,page=page,more=bool(more))
    out['answer']=f'{title} · 第 {page} 页，共显示 {len(data)} 条。' if data else f'{title} · 本页没有匹配记录。'
    if ids:out['ids']=[r[0] for r in data if IDENTIFIER.fullmatch(r[0])][:5]
    return out

def prompt(msg):
    return result(msg,'clarify')

def search_customer(text):
    code=re.search(r'(?:客户编号|客户号|客户编码)\s*[:：]?\s*([A-Za-z0-9_-]{1,80})|(?<![a-zA-Z0-9])(KH[0-9]+)',text,re.I)
    if code:return (code[1] or code[2]).strip()
    m=re.search(r'(?:搜索客户|查找客户|查询客户|客户姓名|客户名称|客户搜索|按姓名查|查客户|客户\s+)\s*[:：]?\s*(.+)',text)
    if not m:return None
    key=re.split(r'(?:的)?(?:历史贷款|贷款历史|历史申请|贷款记录|风险记录|风控记录|档案变更|基本信息|客户档案|档案|资料|详情|信息|资产|负债|联系方式|编号|名单|列表|清单|风险处理)',m[1])[0].strip(' ：:？?。')
    return key[:80] if key else None

def customer_row(get,cid):
    row=get('customers/'+str(cid))
    if int(row['id'])!=cid:raise ValueError('客户不一致，请重新查询')
    return row

def customer_query(q,get,ref,cid,page):
    key=search_customer(q)
    if re.fullmatch(r'(?:搜索客户|查找客户|查询客户|客户编号|客户姓名|客户号)[ ：:]*',q):
        return prompt('请输入客户姓名或编号，例如“搜索客户 张三”。')
    history=re.search('历史贷款|贷款历史|贷款记录|历史申请|申请历史|名下贷款|所有贷款|全部贷款|之前借过|贷款明细|借款记录',q)
    risk=re.search('客户风险记录|风险处理|风控记录|客户风险历史|客户风险变更|客户风险操作',q)
    changes=re.search('档案变更|客户变更|资料变更|修改历史',q)
    detail=re.search('资产|负债总额|联系方式|联系人|出生日期|年龄|客户标签|客户详情|客户档案|客户资料|客户信息|用户信息|个人资料|个人信息|这个人的信息|他的资料|她的资料|所在城市|职业|工作单位|客户编号',q)
    listing=re.search('客户列表|客户清单|客户名单|所有客户|全部客户|有哪些客户',q)
    if not (key or history or risk or changes or listing or (detail and (cid or re.search('资产|负债总额|联系方式|联系人|出生日期|年龄|客户标签',q)))):return
    if key or listing:
        ref=''
        matches=get('customers?'+urlencode({'q':key or '','page':1 if key else page}))
        if key and page>1 and matches['total']!=1:
            matches=get('customers?'+urlencode({'q':key,'page':page}))
        rows=matches['rows']
        if not key or matches['total']!=1 or not rows:
            return table('客户查询','客户编号 姓名 重点观察 已冻结',[
                [r['code'],r['name'],r.get('watch',False),r.get('frozen',False)] for r in rows],
                page,paged=True,more=page*20<matches['total'],facts={'匹配客户数':matches['total']},
                choices=['客户编号 '+r['code']+' 的档案' for r in rows])
        cid=int(rows[0]['id'])
    elif ref:
        cid=int(get('cases/'+ref)['customer_id'])
    if not cid:return prompt('请先指定申请，或输入“搜索客户 姓名”或“客户编号 编号”。')
    client=customer_row(get,cid)
    name=client['name']
    target=dict(customer=cid,ref=ref,customerName=name)
    if history:
        return desk(get,page,cid,name)
    if risk:
        entries=get(f'risk/customers/{cid}')
        return table(f'{name} · 客户风险处理记录','时间 操作 经办人 意见',[
            [time_label(r.get('created_at')),r['action'],r.get('actor_id'),r.get('note')] for r in entries],page,**target)
    if changes:
        return table(f'{name} · 档案变更','时间 版本 操作人',[
            [time_label(r.get('created_at')),r.get('version'),r.get('actor_id')] for r in client.get('changes',[])],page,**target)
    data=client.get('profile') or {}
    fields={'申请人':name,'客户编号':client['code'],**select(data,{'shop':'商户或工作单位','city':'所在城市','occupation':'职业'}),
            '重点观察':show(client.get('watch',False)),'冻结':show(client.get('frozen',False))}
    if ref:fields['关联申请']=ref
    if re.search('资产|负债总额|财务档案',q):fields.update(select(data,{'assets':'资产（元）','liabilities':'负债（元）'}))
    if re.search('出生日期|年龄',q):
        fields['出生日期']=show(data.get('birth'))
        if data.get('birth'):
            born=datetime.fromisoformat(data['birth']).date()
            now=datetime.now(timezone(timedelta(hours=8))).date()
            fields['年龄']=now.year-born.year-int((now.month,now.day)<(born.month,born.day))
    if '标签' in q:fields['客户标签']=show(data.get('tags'))
    if re.search('联系人|联系方式',q):
        fields['联系人（脱敏）']=['****'+str(c.get('phone',''))[-4:] for c in data.get('contacts',[]) if c.get('phone')] or ['未登记']
    return summary('客户档案',fields,**target)

def desk(get,page,cid=0,name=''):
    data=get('desk?'+urlencode(dict(customerId=cid,offset=(page-1)*SIZE,size=SIZE+1)))
    cases=data['cases']
    return table(name+' · 贷款记录' if cid else '工作台申请清单','申请编号 受理时间 产品 金额（元） 状态 经办人',[
        [r['id'],time_label(r['created']),r['terms'].get('name'),r['amount'],STATES.get(r['state'],r['state']),r['owner']]
        for r in cases[:SIZE]],page,paged=True,more=len(cases)>SIZE,ids=True,customer=cid,customerName=name)

def products(q,get,page):
    match=re.search(r'产品(?:编号|详情|ID|号)?\s*[:：#]?\s*([0-9]{1,15})',q,re.I)
    version=re.search(r'(?:版本|V)\s*([1-9]\d{0,8})',q,re.I)
    if match:
        pid=int(match[1])
    else:
        rows=get('products')
        if '在售' in q:rows=[r for r in rows if r['product']['active']]
        names=[r for r in rows if r['product']['name'] in q or r.get('code') and r['code'] in q]
        if len(names)!=1:
            return table('贷款产品','编号 名称 年利率(%) 额度上限（元） 在售',[
                [r['id'],r['product']['name'],r['product']['rate'],r['product']['maxAmount'],r['product']['active']] for r in rows],
                page,choices=['产品详情 '+str(r['id']) for r in rows[(page-1)*SIZE:page*SIZE]])
        pid=int(names[0]['id'])
    data=get(f'products/{pid}'+('?version='+version[1] if version else ''))
    return summary('产品详情',{'产品编号':pid,**select(data,{'name':'产品','version':'版本','category':'分类','rate':'年利率（%）',
        'fee':'增信费率（%）','minAmount':'最低额度（元）','maxAmount':'最高额度（元）','minTerm':'最短期限（月）',
        'maxTerm':'最长期限（月）','minAge':'最低年龄','maxAge':'最高年龄','methods':'还款方式','active':'在售',
        'sellingPoints':'卖点','description':'说明'})})

def finance(q,get,ref,page):
    if not ref:return prompt('请指定申请编号后查询还款计划或交易明细。')
    data=get('finance/'+ref)
    if not data['plan'] and not data['ledger']:
        return prompt('这笔申请没有还款计划和入账记录，请核实是否已放款。')
    facts=select(data,{'funded':'已放款（元）','netPaid':'净还款（元）','remainingPrincipal':'剩余本金（元）',
        'outstanding':'尚需支付（元）','balanced':'对账一致'})
    if data.get('notice'):facts['数据说明']=data['notice']
    if re.search('还款计划|还款日期|下次还款|每期|分期明细|利息多少|下一期',q):
        plan=data['plan']
        if re.search('下次|下一期',q):
            plan=[p for p in plan if p['principal']+p['interest']>p['paid_principal']+p['paid_interest']][:1]
        return table('还款计划（元）','期次 应还日 本金 利息 已还本金 已还利息',[
            [p[k] for k in ('period_no','due_date','principal','interest','paid_principal','paid_interest')] for p in plan],
            page,ref=ref,facts=facts)
    return table('交易明细（元）','时间 类型 金额 渠道 流水号',[
        [time_label(r.get('created_at')),r['kind'],r['amount'],r.get('channel'),r.get('reference_no')] for r in data['ledger']],
        page,ref=ref,facts=facts)

def risk(q,get,ref,page):
    if re.search('策略回放|回放策略|回放版本|策略.*回放',q) and not re.search('%|％',q):
        v=re.search(r'[1-9]\d{0,8}',q)
        if not v:return prompt('请指定策略版本，例如“策略回放 1”。')
        data=get(f'risk/strategies/{v[0]}/replay')
        names={'added':'新增','removed':'解除','kept':'持续命中','neither':'均未命中'}
        groups=data['groups']
        return table('策略回放','申请编号 变化',[[i,names[k]] for k in names for i in groups.get(k,[])],
            page,ids=True,facts={'现行版本':data['previous'],'候选版本':data['candidate'],
            **{v:len(groups.get(k,[])) for k,v in names.items()}})
    if re.search('策略列表|历史策略|策略历史|策略版本列表|所有策略|策略版本记录',q):
        rows=get('risk/strategies')
        return table('策略版本列表','版本 状态 规则数',[[r['version'],r['status'],len(r['rules'])] for r in rows],page)
    if re.search('当前策略|生效策略|现行策略|生效的风控策略|当前风控|现行风控|风控策略|当前风险规则',q):
        data=get('risk/active')
        return table('生效策略','编号 字段 条件 阈值 分值 启用 说明',[
            [r.get(k) for k in ('code','field','op','threshold','points','enabled','reason')] for r in data['rules']],
            page,facts={'版本':data['version']})
    alerts=re.search('风险预警|风控预警|风控告警|风险告警',q)
    if alerts or re.search('风险评估记录|风险评估历史|历史风险评估|风险报告历史|风险变化|历次风评|风险历史|风评记录',q):
        if alerts:rows=get('risk/alerts?page='+str(page))
        elif not ref:return prompt('请提供申请编号后查询风险评估记录。')
        else:rows=get('risk/cases/'+ref)
        out=[]
        for r in rows:
            report=r['report']
            out.append([r.get('caseId',ref),report.get('asOf'),report['version'],report.get('points'),
                        [hit['rule']['reason'] for hit in report.get('hits',[])]])
        return table('风险预警' if alerts else '风险评估记录','申请编号 日期 版本 分值 命中原因',out,page,
            ids=bool(alerts),ref='' if alerts else ref,paged=bool(alerts),more=len(rows)==20)

def system_query(q,get,page):
    if re.search('系统设置|系统配置|工作台设置|审批开关|审批是否开启|系统公告',q):
        return summary('工作台设置',select(get('settings'),{'approvalEnabled':'开启审批','defaultPageSize':'每页记录数',
              'riskWarningThreshold':'预警阈值','announcement':'公告','version':'版本'}))
    if re.search('当前员工|我的账号|当前账号|我的部门|我是谁',q):
        return summary('当前员工',select(get('identity/me'),{'id':'员工编号','name':'姓名','departmentId':'部门编号','role':'本地岗位'}))
    if re.search('员工列表|员工清单|人员名单|员工名单',q):
        staff=get('staff?offset='+str((page-1)*100))
        return table('员工列表','编号 姓名 部门 岗位 状态',[[s.get(k) for k in ('id','name','departmentId','roleCode','status')]
                    for s in staff],page,paged=True,more=len(staff)==100)
    if re.search('部门列表|岗位权限|角色权限|角色列表|权限列表',q):
        data=get('staff/options')
        if '部门' in q:
            return table('部门列表','编号 部门',[[r['id'],r['name']] for r in data['departments']],page)
        return table('角色权限','角色 权限',[[r['code'],[p['permission_code'] for p in data['permissions']
                    if p['role_code']==r['code']]] for r in data['roles']],page)
    if re.search('我的日志|我的操作记录|个人操作记录|个人日志',q):
        return table('个人操作记录','时间 操作 结果',[[time_label(r['time']),r['kind'],r['result']] for r in get('identity/logs')],page)
    if not re.search('回执|日志|操作记录',q):return
    rid=re.search(r'(?:请求编号|请求号|回执|#)\s*[:：#]?\s*([a-zA-Z0-9_-]{1,80})(?![a-zA-Z0-9_/.-])',q)
    request=rid[1] if rid else ''
    if '回执' in q:
        if not request:return prompt('请输入回执对应的请求编号。')
        receipt=get('receipts/'+request)
        fields={'请求编号':request}
        for key,name in [('id','业务编号'),('state','状态'),('version','版本'),('ledgerId','账本编号'),
                         ('decision','复核结果'),('duplicate','重复请求'),('outstanding','尚需支付（元）')]:
            if key in receipt:fields[name]=receipt[key]
        return summary('已找到本人的执行回执',fields)
    if ('#' in q or '请求编号' in q) and not request:return prompt('请求编号格式不正确，请重新输入。')
    if '审计日志' in q:
        rows=get('audit?'+urlencode(dict(requestId=request,offset=(page-1)*100)))
        total=None
    else:
        key=re.split(r'操作日志|操作记录|日志',q,1)[-1].strip(' ：:？?。')
        if request or key in ('列表','清单'):key=''
        data=get('desk/logs?'+urlencode(dict(q=key[:80],requestId=request,page=page,size=SIZE)))
        rows,total=data['rows'],data['total']
    return table('审计日志' if total is None else '操作日志','时间 经办人 操作 对象 结果 请求编号',
        [[time_label(r.get('time',r.get('created_at'))),r.get('actor_id'),r.get('action'),r.get('target_id'),
          r.get('result'),r.get('request_id')] for r in rows],page,paged=True,
        more=len(rows)==100 if total is None else page*SIZE<total,facts={} if total is None else {'匹配数':total})

def query(q,get,ref,customer,page):
    if re.search('调查报告|信贷调查|综合调查|尽职调查|授信调查|综合核查|制度|条款|规定|政策|手册|合规',q):return
    data=system_query(q,get,page)
    if data:return data
    if re.search('产品列表|产品清单|贷款产品|产品详情|产品编号|所有产品|有哪些产品|在售产品|产品利率|产品[ #：:]*[0-9]|产品查询|产品目录',q):
        return products(q,get,page)
    if re.search('工作台清单|工作台数据|所有申请|全部申请|工作台申请|全部贷款申请',q):
        return desk(get,page)
    if re.search('最近|最新',q) and re.search('申请|贷款',q):return
    data=customer_query(q,get,ref,customer,page)
    if data:return data
    data=risk(q,get,ref,page)
    if data:return data
    if re.search('审批历史|审批记录|审批过程|审批意见|审批流程记录|流转记录|审批轨迹|审批进度记录',q):
        if not ref:return prompt('请先指定申请编号，再查询审批记录。')
        rows=get('cases/'+ref)['events']
        return table('审批记录','时间 经办人 动作 原状态 新状态 意见',[
           [time_label(r.get('created_at')),r.get('actor_id'),r.get('action'),STATES.get(r.get('from_state'),r.get('from_state')),
            STATES.get(r.get('to_state'),r.get('to_state')),r.get('note')] for r in rows],page,ref=ref)
    if re.search('贷后提醒列表|贷后任务列表|催收列表',q):
        rows=get('collections?page='+str(page))
        return table('贷后提醒列表','申请编号 应还日 逾期天数 逾期金额 下次跟进 承诺日',[
            [r.get(k) for k in ('id','due','late','overdue_amount','next_contact','promised_on')] for r in rows],
            page,ids=True,paged=True,more=len(rows)==50)
    if re.search('跟进记录|跟进历史|催收记录|催收历史|跟进明细|贷后记录',q):
        if not ref:return prompt('请先指定申请编号，再查询跟进记录。')
        rows=get('collections/'+ref)
        return table('贷后跟进记录','时间 经办人 意见 下次跟进 承诺日',[
            [time_label(r.get('created_at')),r.get('actor_id'),r.get('note'),r.get('next_contact'),r.get('promised_on')] for r in rows],page,ref=ref)
    if re.search('还款金额|还了多少|放款金额|已还金额|还款记录|还款明细|还款计划|还款日期|下次还款|下一期|利息多少|分期明细|入账明细|交易明细|账务明细|账本|剩余本金|尚需支付|还欠多少|还款流水|放款记录',q):
        return finance(q,get,ref,page)
    if re.search('核准金额|审批金额|核准期限|合同利率|利率多少',q):
        if not ref:return prompt('请先指定申请编号，再查询核准信息。')
        doc=get('cases/'+ref)
        return summary('核准信息',{'核准金额（元）':show(doc.get('approved_amount')),
            '核准期限（月）':show(doc.get('approved_term')),'受理时产品年利率（%）':show(doc.get('product',{}).get('rate'))},ref)

def dispatch(text,ref,get,customer=0,page=1):
    paths=[]
    def read(path):
        path_name=path.split('?')[0].split('/')[0]
        if path_name not in paths:paths.append(path_name)
        return get(path)
    try:
        data=query(text,read,ref,customer,page)
    except Unavailable as exc:
        return prompt(str(exc))
    if data and data.get('tool')=='data':
        data['steps']=['只读查询 '+name for name in paths]+['筛选展示字段']
    return data
