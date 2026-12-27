from fastapi.testclient import TestClient
import pytest
from server import main,core

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'dialogue.sqlite')
    with TestClient(main.app,headers={'X-Lab':'1'}) as c:
        c.post('/api/v3/session').raise_for_status()
        yield c

def ask(c,text,**params):
    r=c.post('/api/v3/ask',json={'text':text,'mode':'rules',**params})
    assert r.is_success,r.text
    return r.json()

def test_lookup(client):
    rows=sorted(core.read()[1],key=lambda c:(-c['created'],c['id']))
    for mode in ('local','rules'):
        res=ask(client,'最新一笔贷款申请是什么',mode=mode)
        assert res['tool']=='lookup' and res['ref']==rows[0]['id']
        assert res['ref'] in res['answer'] and not res['docs']
    assert ask(client,'最近三笔贷款申请')['ids']==[c['id'] for c in rows[:3]]
    assert ask(client,'最新一笔待复核申请')['ref']==next(c['id'] for c in rows if c['s']==2)
    assert ask(client,'帮我批准最新一笔贷款申请')['source']=='guard'
    assert ask(client,'最近十笔申请')['tool']=='clarify'
    assert ask(client,'最新一笔贷款申请的申请人是谁')['facts']['申请人']==rows[0]['person']['name']

def test_profile(client):
    first=ask(client,'最新一笔贷款申请是什么')
    assert ask(client,'这个人的信息给我调出来')['tool']=='clarify'
    for query in ('这个人的信息给我调出来','把他的资料调出来','查看客户档案','这位申请人的基本信息','用户信息','她在哪个城市'):
        r=ask(client,query,ref=first['ref'],mode='local')
        assert r['tool']=='profile' and r['ref']==first['ref']
        person=core.read()[2][r['ref']]['person']
        assert r['facts']['申请人']==person['name']
        assert r['facts']['商户或工作单位']==person['shop']
        assert r['facts']['所在城市']==person['city']
        assert r['facts']['职业']==person['occupation']
        assert '缺少材料' not in r['facts'] and '补交' not in r['answer']
    another=next(c for c in core.read()[1] if c['customer']!=person['id'])
    r=ask(client,'下一笔呢',topic='profile',ref=first['ref'],prior=[first['ref'],another['id']])
    assert r['facts']['客户编号']==another['person']['code']
    assert ask(client,'最新一笔申请的客户信息')['tool']=='profile'
    assert ask(client,'修改这个人的信息',ref=first['ref'])['source']=='guard'
    assert ask(client,'这个人还缺什么材料',ref=first['ref'])['tool']=='materials'

def test_focus(client):
    start=ask(client,'最新一笔贷款申请是什么')
    window=start['window']
    assert ask(client,'下一笔呢',ref=start['ref'],prior=window)['ref']==window[1]
    assert ask(client,'第二笔是谁的',prior=window)['facts']['申请人']
    assert ask(client,'它的期限呢',ref=window[1],prior=window)['ref']==window[1]
    assert ask(client,'那还缺什么？',ref=window[1])['tool']=='materials'
    assert ask(client,'那第三笔呢',ref=window[1],prior=window,topic='materials')['tool']=='materials'
    assert ask(client,'上一笔',ref=window[2],prior=window)['ref']==window[1]
    assert ask(client,'第六笔',ref=window[2],prior=window)['tool']=='clarify'
    assert ask(client,'它的还款金额是多少',ref=window[2])['tool']=='clarify'
    assert ask(client,'他叫什么名字',ref=window[2])['facts']['申请人']
    assert ask(client,'最新一笔申请还缺什么')['tool']=='materials'
    assert ask(client,'它的期限呢')['tool']=='clarify'
    assert ask(client,'清除上下文',ref=window[2],prior=window)['tool']=='reset'
    assert client.post('/api/v3/ask',json=dict(mode='rules',text='第二笔',prior=['RE260145','../bad'])).status_code==422
