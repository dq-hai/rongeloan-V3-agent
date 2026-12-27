"""Held-out spoken queries with different counts for clients, loans and applications."""
from workflows import Question,ask
from portfolio import interpret
from planner_catalog import TOOLS
from pathlib import Path
import json
bank=json.loads((Path(__file__).resolve().parents[1]/'ai-service/intent_examples.json').read_text('utf8'))
assert {name[5:] for name in bank if name.startswith('tool.')}==set(TOOLS)
examples={q for group in bank.values() for q in group}
calls=[]
def get(path):
    calls.append(path)
    if path=='customers?q=&page=1':return dict(total=57,rows=[])
    assert path=='reports/summary',path
    return dict(total=160,amount='470000',fundedCount=98,activeCount=78,settledCount=20,
        fundedAmount='310000.01',remainingPrincipal='170123.62',overdueCount=7,
        borrowerCount=46,activeBorrowers=40,open=19)
queries={
    '310,000.01 元':['现在一共借出去多少钱','借出去多少','放了几个亿','贷款总共多少钱','放贷总金额','贷了多少款','能告诉我累计投放规模吗'],
    '170,123.62 元':['在外头的钱还有多少','账上还有多少未收本金','还剩多少钱没收回来'],
    '98 笔':['一共多少笔贷款','算上已经还清的共贷出去几单','现在系统里有几笔贷款','做了多少笔借款'],
    '78 笔':['多少笔还没还完','还款中的贷款有几笔','有几单没结清'],
    '20 笔':['多少笔是已经结清的'],
    '57 位':['多少用户','咱们这儿有几户','我们目前服务了多少名客户','咱库里建了几份客户档案','客户人数有多少'],
    '46 位':['有几个人跟我们借过钱','借款人一共有几位','多少用户贷过款'],
    '40 位':['查一下还在还贷的人数','有多少人还欠着钱'],
    '160 笔':['申请一共有多少笔','一共有多少借款申请'],
    '19 笔':['手上还有几单没办完'],
    '7 笔':['贷款有几笔逾期'],
    '139,876.39 元':['已收回多少本金']
}
for expected,questions in queries.items():
    for q in questions:
        calls.clear()
        assert q not in examples
        out=ask(Question(text=q,mode='local'),get,[])
        assert out['tool']=='stats' and expected in out['answer'] and 'BGE' in out['model'],(q,out)
        assert len(calls)==1 and not out['ids']
        if expected=='170,123.62 元':assert '累计放款本金' not in out['facts']
for q in ('今年借出去多少钱','上个月，放款几笔一共多少钱','王小明有多少笔贷款','一共有多少笔坏账','上个月的贷款总额','有多少逾期客户','有多少笔贷款超过十万元'):
    calls.clear()
    out=ask(Question(text=q,mode='local'),get,[])
    assert out['tool']=='clarify' and not calls,(q,out)
for q in ('这笔贷款还剩多少钱','RE260145 剩余本金','贷款利率怎么算','他的贷款有多少','客户编号 KH00001 的历史贷款'):
    assert not interpret(Question(text=q,mode='local'),get),q
assert '20 笔' in ask(Question(text='其中结清的呢',topic='portfolio',mode='local'),get,[])['answer']
for mode in ('rules','planner','local'):
    calls.clear()
    out=ask(Question(text='多少笔贷款和多少个用户',mode=mode),get,[])
    assert '98 笔' in out['answer'] and '57 位' in out['answer'] and len(calls)==2,(mode,out)
    if mode!='rules':assert out['orchestration']['tokens']>0
print(sum(map(len,queries.values())),'held-out portfolio queries, scope constraints, follow-up and mixed metrics passed')
