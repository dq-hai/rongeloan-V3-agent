"""Translate the offline lab snapshot into the read-only graph tool contract."""
from datetime import date, datetime
from decimal import Decimal
import re
import sys
from . import agent
from .core import BASE, read
from . import demo_queries

EXTENDED=re.compile('调查报告|综合调查|尽职调查|授信调查|信贷调查|综合核查|日报|周报|月报|趋势|经营分析|逾期清单|预警清单|跟进清单')
for folder in (BASE.parent/'ai-service',BASE.parent/'.local/ai-packages'):
    if folder.is_dir() and str(folder) not in sys.path:sys.path.append(str(folder))


def summary(rows):
    days={}
    total=Decimal(0)
    for c in rows:
        key=(datetime.fromtimestamp(c['created']/1000).date()-date(1970,1,1)).days
        day=days.setdefault(key,dict(dayIndex=key,quantity=0,volume=Decimal(0)))
        day['volume']+=Decimal(str(c['amount']))
        day['quantity']+=1
        total+=Decimal(str(c['amount']))
    todo=[r['id'] for r in rows if r['s']<4]
    funded=[r for r in rows if r['s'] in (4,5)]
    active=[r for r in funded if r['s']==4]
    return dict(total=len(rows),open=len(todo),ids=todo[:5],amount=format(total,'.2f'),
                fundedCount=len(funded),activeCount=len(active),settledCount=len(funded)-len(active),
                borrowerCount=len({r['customer'] for r in funded}),activeBorrowers=len({r['customer'] for r in active}),
                fundedAmount=sum((Decimal(str(r['amount'])) for r in funded),Decimal(0)),
                remainingPrincipal=sum((Decimal(str(r['balance'])) for r in active),Decimal(0)),
                overdueCount=sum(r['late']>0 for r in active),
                days=list(days.values()),today=str(date.today()))


def local_prompt(prompt):
    with agent.LOCK:
        return agent.generate("只选择候选提示编号。",prompt,"local")


def investigate(x,session=None):
    try:
        from workflows import Question,ask
    except ImportError as exc:
        raise ValueError('缺少本地编排依赖，请安装 v3/requirements.txt 并保留同级 ai-service 目录') from exc
    question=Question(text=x.text,ref=x.ref,prior=x.prior,topic=x.topic,guide=x.guide,customer=x.customer,page=x.page,mode=x.mode if x.mode in ('planner','local') else 'rules')
    result=ask(question,tools(session),[])
    result['steps'].insert(0,'本地演示库 · 读取模拟记录')
    return result


def tools(session=None):
    from dialogue import STATES
    meta,rows,index=read()
    def get(path):
        if path.startswith('desk/recent?stage='):
            stage=path.split('=')[-1]
            selected=(c for c in rows if stage=='ALL' or (stage=='OPEN' and c['s']<4) or c['state']==STATES.get(stage))
            return [dict(c,term_months=c['term']) for c in sorted(selected,key=lambda c:(-c['created'],c['id']))[:5]]
        if path=='reports/summary':return summary(rows)
        if path=='collections':return [c for c in rows if c['s']==4]
        if not path.startswith(('finance/','cases/')):
            return demo_queries.lookup(path,meta,rows,index,session)
        kind,ref=path.split('/')
        if ref not in index:raise ValueError('未找到该演示申请')
        c=index[ref]
        if kind=='finance':
            if c['s'] not in (4,5):
                return dict(plan=[],ledger=[],remainingPrincipal='未放款',outstanding='未放款',balanced='无账务')
            return demo_queries.statement(c)
        hits=[dict(rule=dict(reason=item)) for item in c['flags']]
        others=sum(a['customer']==c['customer'] and a['id']!=ref and a['s']==4 for a in rows)
        risk=dict(version=c['rule']['v'],points='演示规则未评分',hits=hits,
                  facts=dict(BURDEN_PCT=c['burden'],OTHER_OPEN=others))
        return dict(customer_id=c['customer'],version=c['version'],amount=c['amount'],state=c['state'],
                    term_months=c['term'],risk=[risk],details=c,product=c['product'],created=c['created'],
                    approved_amount=c['amount'] if c['s'] in (3,4,5) else None,
                    approved_term=c['term'] if c['s'] in (3,4,5) else None,
                    events=demo_queries.approvals(ref))
    get.lookup=lambda query:[dict(d,code=d['id'])
                             for d in agent.retrieve(query)]
    def plan(choices,prompt,limit):
        from plan_model import run
        return run(agent.model,agent.LOCK,choices,prompt,limit)
    get.planner=plan
    get.generate=local_prompt
    return get
