import pytest
from fastapi.testclient import TestClient
from server import core, operations
from server.main import app

@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'local.sqlite')
    monkeypatch.setattr(operations,'tokens',{})
    with TestClient(app,headers={'X-Lab':'1'}) as c:
        c.base_url='http://testserver/api/v3/identity/'
        yield c

def auth(api,**kw):
    result=api.post('admin/login',json=kw or operations.external('catalog')['demo'])
    assert result.status_code==200,result.text
    api.headers.update({'Authorization':'Bearer '+result.json()['data']['token']})

def test_identity(api):
    assert api.get('logs').status_code==401
    prefix='11010119900101123'
    checksum='10X98765432'[sum(int(i)*w for i,w in zip(prefix,[7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]))%11]
    info={'idCard':prefix+checksum,'name':'测试账号'}
    result=api.post('auth/register',json={**info,'password':'Test!1234'})
    uid=result.json()['data']['username']
    assert len(uid)==6 and uid.isdigit()
    auth(api,username=uid,password='Test!1234')
    assert api.post('auth/change-password',json={'oldPassword':'wrong','newPassword':'Test!1235'}).status_code==403
    assert api.post('auth/change-password',json={'oldPassword':'Test!1234','newPassword':'Test!1235'}).status_code==200
    assert api.get('logs').status_code==401
    auth(api,username=uid,password='Test!1235')
    assert api.post('auth/reset-password',json={**info,'newPassword':'New!12345'}).status_code==200
    assert api.get('logs').status_code==401
    auth(api,username=uid,password='New!12345')
    assert api.post('logout').is_success and api.get('logs').status_code==401
    with core.connect() as db:
        saved=operations.get(db,'accounts')[uid]
        assert 'New!12345' not in str(saved) and info['idCard'] not in str(saved)


def test_features(api):
    api.base_url='http://testserver/api/v3/'
    def role(n): assert api.post('session?role='+str(n)).is_success
    def lab(): return api.get('workspace').json()
    def write(path,body):
        return api.post(path,json=body,headers={'X-Request-ID':__import__('uuid').uuid4().hex})
    def manage(**body):return write('manage?revision='+str(lab()['revision']),body)
    role(0)
    assert manage(name='样本',city='成都',shop='示例店',occupation='零售',scores=[.2,.4,.1],birth='1990-01-01',employed='2010-01-01').is_success
    u=lab()['customers'][-1];assert u['level']=='C'
    risk=dict(customer=u['id'],action='冻结账号/额度',note='检查')
    assert manage(**risk).status_code==403
    role(1);assert manage(**risk).is_success
    role(0)
    body=dict(product=1,customer=u['id'],term=12,amount=20000,consent=True,income=30000,debt=2000,months=30,purpose='周转',missing=[])
    assert write('cases',body).status_code==422
    body['customer']=1
    cid=write('cases',body).json()['id']
    def act(a,v,**kw):
        return write('cases/'+cid+'/events',dict(action=a,version=v,note='资料核查',confirm=True,**kw))
    cfg=lab()['settings'];cfg.update(defaultPageSize=20,approvalEnabled=False)
    role(3);assert manage(**cfg).is_success
    role(0);assert act('提交复核',1).status_code==403
    role(3);assert manage(**{**cfg,'approvalEnabled':True}).is_success
    role(0);assert act('提交复核',1).is_success
    role(1);assert act('复核通过',2,approvedAmount=30000).status_code==422
    assert act('复核通过',2,approvedAmount=15000,loanTerm=6).is_success
    detail=api.get('cases/'+cid).json()
    assert detail['requestedAmount']==20000 and detail['amount']==15000 and len(detail['quote']['plan'])==6
    assert len(api.get('cases').json()['rows'])==20
    assert all(r['product']['id']==1 for r in api.get('cases?product=1').json()['rows'])
    assert any(r['id']==cid for r in api.get('analysis').json()['rows'])

def test_maturity(api):
    api.base_url='http://testserver/api/v3/'
    assert api.post('session?role=3').is_success
    product={**api.get('workspace').json()['products'][0],'method':'到期一次性还本付息'}
    product.pop('v')
    def write(path,body):
        return api.post(path,json=body,headers={'X-Request-ID':__import__('uuid').uuid4().hex})
    assert write('config?revision=0',product).is_success
    api.post('session?role=0')
    case=dict(product=1,customer=1,term=12,amount=10000,consent=True,income=30000,debt=2000,months=30,purpose='周转',missing=[])
    path='cases/'+write('cases',case).json()['id']
    for version,(role,action) in enumerate([(0,'提交复核'),(1,'复核通过'),(1,'模拟签约放款'),(2,'整期还款')],1):
        api.post('session?role='+str(role))
        assert write(path+'/events',dict(action=action,version=version,note='核对',confirm=True)).is_success
        c=api.get(path).json()
        if action=='模拟签约放款':
            plan=c['quote']['plan']
            assert c['due']==plan[-1]['due'] and sum(x['total'] for x in plan[:-1])==0 and plan[-1]['total']==10480
    assert c['state']=='已结清' and c['balance']==0
