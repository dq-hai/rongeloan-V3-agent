"""Run without model weights or network. Exercise genuine graph, mocked inference and transport."""
from fastapi import HTTPException
from workflows import Question,ask
from planner_catalog import TOOLS

def run(q,picks,rows,**extra):
    calls=[]
    def get(path):
        calls.append(path)
        item=rows[path.split('?')[0]]
        if isinstance(item,Exception):raise item
        return item
    def infer(choices,prompt,limit):
        item=picks.pop(0) if picks else choices[:1]
        if isinstance(item,Exception):raise item
        return ','.join(TOOLS[k].label for k in item),{'completion_tokens':2}
    get.planner=infer
    out=ask(Question(text=q,mode='planner',**extra),get,[])
    return out,calls

q='查询最新一笔申请的客户档案、审批记录和还款计划'
for simulate in ([],TimeoutError()):
    out,calls=run(q,[],{'desk/recent':simulate})
    assert len(calls)==1 and not out['orchestration']['completed'] and out['warnings']
users=[dict(id=i,name='同名',code='KH'+str(i)) for i in (1,2)]
out,calls=run('查找客户 同名 的历史贷款和客户档案',[],{'customers':dict(total=2,rows=users)})
assert len(calls)==1 and len(out['sections'][0]['choices'])==2 and '客户档案' in out['orchestration']['skipped']
try:run('员工列表和角色权限',[],{'staff':HTTPException(403),'staff/options':HTTPException(403)})
except HTTPException as e:assert e.status_code==403
else:raise AssertionError('permission error swallowed')
for error in (OSError(),['staff']):
    out,calls=run('产品列表和系统设置',[error],{'settings':{},'products':[]})
    assert set(calls)=={'settings','products'} and out['orchestration']['fallback'] and out['source']=='rules'
out,calls=run('请批准申请并查看客户档案',[],{})
assert out['source']=='guard' and not calls
doc=dict(id='RE260145',customer_id=17,state='INITIAL',amount=30000,term_months=12,details={'missing':['证明']},events=[])
records={'desk/recent':[doc],'cases/RE260145':doc,'customers/17':dict(id=17,code='KH17',name='测试',materials=[])}
out,calls=run(q,[['recent','case','person','money']],records)
assert calls==['desk/recent?stage=ALL','cases/RE260145','customers/17'],calls
assert '还款账务' in out['orchestration']['skipped'] and len(out['sections'])==4,out['warnings']
out,calls=run('全面核查 RE260145',[['case'],['files']],records)
assert calls==['cases/RE260145','customers/17'] and '材料核查' in out['orchestration']['completed'],out
assert '1笔登记缺件' in out['orchestration']['decisions'][-1]['observation']
out,calls=run('产品列表和系统设置',[['products','settings']],{'products':TimeoutError(),'settings':{}})
assert out['orchestration']['completed']==['系统设置']
out,calls=run('查看 RE260145 和 RE260146 申请详情与还款计划',[],{
    **records,'cases/RE260146':TimeoutError()})
assert len(calls)==2 and out['ids']==['RE260145'] and '30,000' in out['answer']
out,calls=run('查询客户编号 KH00001 和 KH00002 的客户档案',[],{})
assert not calls and out['tool']=='clarify'
print('Planner graph dependencies, ambiguity, denial, fallback, partial results, adaptive expansion and read-only guard OK')
