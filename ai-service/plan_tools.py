"""Bind planned calls to validated question arguments or identifiers returned by authorized tools."""
import re
from urllib.parse import urlencode
from dialogue import STATES,IDENTIFIER,describe
from planner_catalog import StopPlan,TOOLS
from read_tools import (desk,products,risk,finance,system_query,query,customer_query,
                        summary,table,Unavailable,time_label,show)
from plan_builder import label


def rows_to_targets(job,key,rows,total=None):
    if key!=job.source or job.args['refs']:return
    if not rows:raise Unavailable('清单为空，未继续查询单笔申请。')
    if not job.args['latest'] and (total or len(rows))>1 and not re.search('逐笔|每笔|每一笔|前[一二三四五1-5]',job.text):
        raise Unavailable('匹配多笔申请，请选择编号后继续。')
    n=job.args['count']
    if re.search('逐笔|每笔|每一笔',job.text):n=5
    ids=[r['id'] for r in rows[:n]]
    if any(not IDENTIFIER.fullmatch(r) for r in ids):raise ValueError('申请编号无效')
    job.args['refs']=ids
    job.notes.append(f'{label(key)}提供 {len(ids)} 个申请编号')
    if len(rows)>n and n>1:job.notes.append(f'只展开清单前 {n} 笔')

def execute(job,k,ref):
    get=job.reader
    a=job.args
    q=job.text
    page=job.question.page
    get.allowed={k}
    if job.metrics:
        from portfolio import read_metrics
        return [summary('客户统计' if k=='people' else '贷款统计',read_metrics(job.metrics,k,get))]
    if k=='people':
        data=get('customers?'+urlencode(dict(q=a['key'] or '',page=page)))
        users=data['rows']
        if data['total']==1 and users:
            a['customer']=int(users[0]['id'])
            job.notes.append('唯一匹配，后续使用该客户的编号')
        out=table('客户查询','客户编号 姓名',[[u['code'],u['name']] for u in users],page,paged=True,
                  more=page*20<data['total'],facts={'匹配客户数':data['total']},choices=['客户编号 '+u['code']+' 的档案' for u in users])
        if data['total']!=1 and any(k in deps for deps in job.deps.values()):
            job.add(k,out,ref)
            raise Unavailable('匹配多位客户，请选择客户后再查。' if users else '当前范围没有匹配客户，停止关联查询。')
        return [out]
    if k=='recent':
        stage=next((code for code,name in STATES.items() if name in q and code not in ('FUNDING','WITHDRAWN')),'ALL')
        rows=get('desk/recent?stage='+stage)
        if not rows:raise Unavailable('可见范围内没有对应申请。')
        rows_to_targets(job,k,rows)
        return [table('最近申请','申请编号 状态 申请金额（元） 期数',[
            [r['id'],STATES.get(r['state'],r['state']),r['amount'],r['term_months']] for r in rows[:a['count']]],1,ids=True)]
    if k=='history':
        cid=a['customer'] or (job.case_customers.get(ref,0) if ref else 0)
        if a['key'] and not cid:raise Unavailable('请先选择客户。')
        out=desk(get,page,cid)
        if any(k in deps for deps in job.deps.values()):
            try:rows_to_targets(job,k,[{'id':r[0]} for r in out['rows']])
            except Unavailable:
                job.add(k,out,ref)
                raise
        return [out]
    if k=='case':
        doc=get('cases/'+ref)
        if doc.get('id',ref)!=ref:raise ValueError('申请不一致')
        cid=int(doc['customer_id'])
        if a['customer'] and a['customer']!=cid:raise StopPlan('申请关联客户已变化，请刷新重查。')
        job.case_customers[ref]=cid
        facts=describe({**doc,'id':ref})
        facts['用途']=doc.get('details',{}).get('purpose') or '未登记'
        facts['缺少材料']=doc.get('details',{}).get('missing',[])
        facts['产品']=doc.get('product',{}).get('name','未登记')
        if re.search('核准|审批金额',q):
            facts['核准金额（元）']=show(doc.get('approved_amount'))
            facts['核准期限']=show(doc.get('approved_term'))
        if re.search('风险|偿付|负债|综合|全面|尽调|调查报告',q):
            from workflows import risk as assess
            facts.update(assess(get,ref)[0])
        out=[summary('申请详情',facts,ref)]
        if re.search('审批|流转',q):out.append(query('审批记录',get,ref,0,page))
        return out
    if k in ('person','actions'):
        cid=job.case_customers.get(ref) or a['customer']
        if not cid:raise Unavailable('请先选择客户或提供客户编号。')
        get.allowed.add('person')
        if k=='actions':return [customer_query('客户风险处理记录',get,'',cid,page)]
        fields=' '.join(re.findall('资产|负债总额|联系方式|联系人|出生日期|年龄|客户标签',q))
        out=[customer_query('客户档案 '+fields,get,'',cid,page)]
        if '档案变更' in q:out.append(customer_query('档案变更',get,'',cid,page))
        return out
    if k=='files':
        from workflows import materials
        get.allowed.update(('case','person'))
        facts=materials(get,ref)[0]
        if not facts.get('本申请附件数'):job.notes.append('该申请无关联附件，跳过下载与 OCR')
        return [summary('材料核查',facts,ref)]
    if k=='money':
        want_plan=re.search('计划|期次|下次还款|还款日|下一期|每期',q)
        out=[finance(('下一期' if re.search('下一期|下次还款',q) else '还款计划') if want_plan else '交易明细',get,ref,page)]
        if want_plan and re.search('交易|还款记录|还款明细|流水|入账|账本',q):
            out.append(finance('交易明细',get,ref,page))
        return out
    if k=='summary':
        from workflows import stats
        facts,ids=stats(get,'',q)
        trend=facts.pop('_trend',[])
        return [summary('经营统计',facts,trend=trend)]
    if k=='products':
        data=get('products')
        if '在售' in q:data=[r for r in data if r['product']['active']]
        matched=[r for r in data if r['product']['name'] in q]
        if len(matched)==1:a['product']=str(matched[0]['id'])
        elif len(data)==1:a['product']=str(data[0]['id'])
        return [table('产品列表','编号 产品 年利率（%） 在售',[
            [r['id'],r['product']['name'],r['product']['rate'],r['product']['active']] for r in data],page,
            choices=['产品详情 '+str(r['id']) for r in data[(page-1)*10:page*10]])]
    if k=='product':
        pid=a['product']
        if not pid and ref:
            doc=get.cache.get('cases/'+ref,{})
            pid=doc.get('product_id') or doc.get('product',{}).get('id')
            if not pid and doc.get('product',{}).get('name'):
                get.allowed.add('products')
                matched=[r['id'] for r in get('products') if r['product']['name']==doc['product']['name']]
                if len(matched)==1:pid=matched[0]
        if not pid:raise Unavailable('产品未唯一确定，请选择产品编号。')
        version=re.search(r'产品(?:详情|编号)?\s*\d+\s*(?:版本|v)\s*(\d+)',q,re.I)
        return [products('产品详情 '+str(pid)+(' 版本'+version[1] if version else ''),get,page)]
    if k in ('due','alerts'):
        out=query('贷后提醒列表' if k=='due' else '风险预警',get,'',0,page)
        if any(k in deps for deps in job.deps.values()):
            try:rows_to_targets(job,k,[{'id':r[0]} for r in out['rows']])
            except Unavailable:
                job.add(k,out,ref)
                raise
        return [out]
    if k in ('active','versions','replay','risk'):
        v=a['version'] or str(get.cache.get('risk/active',{}).get('version',''))
        return [risk({'active':'当前风控策略','versions':'策略列表','risk':'风险评估记录','replay':'策略回放 '+v}[k],get,ref,page)]
    if k=='notes':return [query('跟进记录',get,ref,0,page)]
    if k=='roles':
        tasks=['部门列表'] if '部门' in q else []
        if not tasks or re.search('角色|权限|岗位',q):tasks.append('角色权限')
        return [system_query(task,get,page) for task in tasks]
    name=label(k)
    if k in ('logs','audit','receipt') and a['request']:name+=' #'+a['request']
    return [system_query(name,get,page)]
