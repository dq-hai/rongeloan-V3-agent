import uuid
import pytest
from fastapi.testclient import TestClient
from server import main,core

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'actions.sqlite')
    with TestClient(main.app,headers={'X-Lab':'1'}) as c:yield c

def login(c,role):
    c.post('/api/v3/session?role='+str(role)).raise_for_status()

def ask(c,text,expected=200,**context):
    r=c.post('/api/v3/ask',json=dict(text=text,mode='rules',**context))
    assert r.status_code==expected,r.text
    return r.json()

def plan(c,text,**context):
    result=ask(c,text,**context)
    assert 'proposal' not in result and result.get('action'),result
    return result['action']

def decide(c,card,decision='CONFIRM',expected=200,**extra):
    r=c.post('/api/v3/agent/actions',headers={'X-Request-ID':str(uuid.uuid4())},
             json=dict(id=card['id'],decision=decision,**extra))
    assert r.status_code==expected,r.text
    return r.json()

def test_batch(client):
    login(client,3)
    before=core.read()[0]
    card=plan(client,'帮我把年利率超过 4.2% 的贷款产品全部下架')
    assert {r['target'] for r in card['items']}=={'1','2'}
    assert before==core.read()[0]
    assert ask(client,'确认执行')['tool']=='clarify'
    assert before==core.read()[0]
    assert len(plan(client,'请将年利率在 4.2% 以上的产品都停售')['items'])==3
    decide(client,card,expected=422,value='ON')
    result=decide(client,card)
    assert result['count']==2
    assert decide(client,card)['requestId']==result['requestId']
    decide(client,card,'CANCEL',409)
    after=core.read()[0]
    assert after['revision']==before['revision']+1
    assert [x['on'] for x in after['products']]==[False,False,True,True]
    decide(client,plan(client,'上架产品 1'))
    assert core.read()[0]['products'][0]['on']

def test_conflict_rolls_back(client):
    login(client,3)
    batch=plan(client,'下架所有利率大于 4% 的产品')
    decide(client,plan(client,'下架产品 4'))
    decide(client,batch,expected=409)
    assert [x['on'] for x in core.read()[0]['products']]==[True,True,True,False]

def test_guards(client):
    login(client,0)
    ask(client,'下架产品 1',403)
    login(client,3)
    for q in ('帮我放款','删除产品 1','帮我审批','不要下架产品 1','下架所有产品','下架产品 1 并上架产品 2',
              '下架利率超过 4 的产品','确认执行','把年利率超过 10% 的贷款产品全部下架'):
        assert 'action' not in ask(client,q),q
    card=plan(client,'将工作台公告改为系统维护')
    assert decide(client,card,'CANCEL')['count']==0
    decide(client,card,expected=409)
    assert core.read()[0]['settings'].get('announcement')!='系统维护'
    card=plan(client,'更新公告：维护完成')
    with core.connect(True) as db:db.execute("UPDATE agent_action SET expires=0 WHERE id=?",(card['id'],))
    decide(client,card,expected=409)
    card=plan(client,'更新公告：维护完成')
    login(client,3)
    decide(client,card,expected=404)
    decide(client,plan(client,'更新公告：维护完成'))
    assert core.read()[0]['settings']['announcement']=='维护完成'

def test_customer_and_follow(client):
    login(client,0)
    meta,rows,_=core.read()
    case=next(c for c in rows if c['s']==4)
    user=next(u for u in meta['customers'] if u['id']==case['customer'])
    card=plan(client,'把这个客户的城市改为测试城',ref=case['id'])
    assert card['items'][0]['before']==user['city']
    decide(client,card)
    decide(client,plan(client,'把客户 '+user['code']+' 的职业改为店主'))
    new=core.read()[2][case['id']]['person']
    assert new['city']=='测试城' and new['occupation']=='店主'
    login(client,2)
    card=plan(client,'登记跟进 '+case['id']+'：已联系，下次联系明天')
    decide(client,card)
    current=core.read()[2][case['id']]
    assert current['follow']=='已联系' and current['nextContact'] in card['items'][0]['after']
    assert current['version']==case['version']+1
    history=ask(client,'跟进记录',ref=case['id'])
    assert current['nextContact'] in history['rows'][0]
    assert 'action' not in ask(client,'登记跟进 '+case['id']+'：已联系，下次联系2000-01-01')
