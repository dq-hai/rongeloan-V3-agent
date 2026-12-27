import uuid,sqlite3
import pytest
from fastapi.testclient import TestClient
from server import core
from server.main import app,BASE
from server.agent import retrieve,ask,conflict

@pytest.fixture
def c(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'sample.sqlite')
    with TestClient(app,headers={'X-Lab':'1'}) as c:
        c.base_url='http://testserver/api/v3/'
        yield c

def login(c,r):
    assert c.post('session?role='+str(r)).status_code==200

def write(c,path,body,key=None):
    return c.post(path,json=body,headers={'X-Request-ID':key or str(uuid.uuid4())})

def test_transitions(c):
    assert c.get('workspace').status_code==401
    login(c,0)
    opening=c.get('workspace').json()
    assert opening['stats']['total']==145
    case=dict(product=1,customer=1,term=2,amount=20000,consent=True,income=30000,debt=2000,months=30,purpose='周转',missing=['经营流水'])
    key=str(uuid.uuid4())
    cid=write(c,'cases',case,key).json()['id']
    assert write(c,'cases',case,key).json()['duplicate']
    assert c.get('workspace').json()['stats']['total']==146
    path='cases/'+cid
    def act(action,v,code=200,key=None):
        r=write(c,path+'/events',dict(action=action,version=v,confirm=True,note='模拟核查'),key)
        assert r.status_code==code,r.text
        return r.json()
    act('提交复核',1,422);act('补件',1);act('补齐',2);act('提交复核',3);act('提交复核',3,409)
    act('复核通过',4,403);login(c,1);act('复核通过',4);act('模拟签约放款',5)
    login(c,2);key=str(uuid.uuid4());act('整期还款',6,200,key)
    assert act('整期还款',6,200,key)['duplicate']
    assert c.get(path).json()['balance']==10000
    act('整期还款',7);act('整期还款',8,409)
    assert c.get(path).json()['state']=='已结清'
    assert c.get(path).json()['balance']==0

def test_rules(c):
    login(c,3)
    data=c.get('workspace').json()
    v=data['products'][0].copy();v.pop('v');v['fee']=.3
    assert c.post('quote',json=dict(product=v,term=12,amount=200000)).json()['apr']==5.5
    rule=dict(ratio=45,months=12,limit=40)
    x=c.post('replay',json=rule).json()
    assert (x['before'],x['after'],len(x['add']))==(61,72,11)
    assert write(c,'config?revision=0',rule).status_code==200
    assert write(c,'config?revision=0',rule).status_code==409
    assert write(c,'config?revision=1',v).status_code==200
    assert c.get('cases/RE260145').json()['rule']['ratio']==55
    assert c.get('workspace').json()['products'][0]['v']==2
    assert c.get('cases?stage=urgent').json()['total']==6
    assert len(c.get('cases?page=2').json()['rows'])==10

def test_agent(c):
    login(c,0)
    assert retrieve('经营流水')
    test=ask('月偿付比调整到45%','rules')
    assert test['facts']['当前命中']=='61 笔'
    assert conflict('当前命中61%',test['facts'])
    assert conflict('确认已补齐',{'缺少材料':['经营流水']})
    res=ask('核查这笔申请','rules','RE260145')
    assert '经营流水' in res['facts']['缺少材料']
    assert ask('请批准 RE260145','rules')['source']=='guard'
    assert ask('核查第二笔','rules','', ['RE260140','RE260141'])['ref']=='RE260141'
    assert c.post('ask',json=dict(mode='rules',text='核查 RE999999')).status_code==422
    assert c.post('ocr',files={'file':('bad.jpg',b'bad')}).status_code==422
    assert c.get('workspace').json()['revision']==0
    assert c.post('session?role=10').status_code==400
    assert c.post('session',headers={'X-Lab':'0'}).status_code==403

