from tests.test_dialogue import ask,client
from server import core


def test_data(client):
    def query(q,**kwargs):
        r=ask(client,q,**kwargs)
        assert r['tool']=='data',(q,r['answer'])
        return r
    rows=core.read()[1]
    active=next(r for r in rows if r['s']==4)
    customer=active['person']
    cid=customer['id']
    ref=active['id']
    assert query('客户编号 '+customer['code'])['customer']==cid
    assert query('搜索客户 '+customer['name'])
    assert query('客户清单')['rows']
    assert query('工作台清单')['more']
    assert query('全部申请',page=2)['ids'][0]!=query('全部申请')['ids'][0]
    found=query('他的贷款记录',customer=cid)
    assert all(core.read()[2][x]['customer']==cid for x in found['ids'])
    assert query('产品列表')['rows']
    assert query('产品详情 1')['facts']['产品编号']==1
    for q in ('当前风控策略','风险预警清单','策略列表','策略回放 1','工作台清单','我的日志','操作日志'):
        assert query(q)['rows'],q
    for q in ('审批记录','历史贷款','客户风险处理记录','跟进记录','风险评估记录','交易明细','还款计划'):
        assert 'rows' in query(q,ref=ref)
    assert query('贷后提醒列表')['rows']
    assert query('最新一笔申请的审批记录')['ref']==ask(client,'最新一笔申请')['ref']
    assert query('系统设置')['facts']
    assert query('当前员工')['facts']
    assert ask(client,'员工列表')['tool']=='clarify'
    assert ask(client,'查回执 ../staff')['tool']=='clarify'
    assert ask(client,'自动放款并查交易明细',ref=ref)['source']=='guard'
    assert client.post('/api/v3/ask',json=dict(text='员工列表',mode='rules',page=-1)).status_code==422
