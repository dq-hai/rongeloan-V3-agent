from datetime import date,datetime
from decimal import Decimal
from fastapi.testclient import TestClient
from server import core,main


def test_graph_on_demo(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'DB',tmp_path/'graph.sqlite')
    with TestClient(main.app,headers={'X-Lab':'1'}) as client:
        base='/api/v3/'
        assert client.post(base+'session?role=2').is_success
        def query(q):
            r=client.post(base+'ask',json={'text':q,'mode':'rules'})
            assert r.is_success,r.text
            return r.json()
        rows=core.read()[1]
        alarms=query('逾期清单')['alerts']
        assert alarms and query('预警清单')['alerts']==alarms
        assert len(alarms)==len({a['id'] for a in alarms})
        assert all(a['draft'] for a in alarms)
        assert query('经营趋势')['trend'][-1]['day']==str(core.date.today())
        for label,start in [('日报',date.today()),('周报',date.today()-core.timedelta(days=date.today().weekday())),('月报',date.today().replace(day=1))]:
            chart=query('经营'+label)['trend']
            assert chart[0]['day']==str(start)
            expected=[r for r in rows if datetime.fromtimestamp(r['created']/1000).date()>=start]
            assert sum(d['quantity'] for d in chart)==len(expected)
            assert sum(Decimal(d['amount']) for d in chart)==sum(Decimal(str(r['amount'])) for r in expected)
        ref=rows[0]['id']
        report=query(ref+' 综合调查报告')
        assert report['report'] and report['ref']==ref and report['docs']
        def check(rid,d):
            return client.post(base+'agent/check',json={'id':rid,'decision':d})
        assert check(report['reportId'],'RETURNED').is_success
        assert check(report['reportId'],'CHECKED').status_code==409
        assert check(query(ref+' 调查报告')['reportId'],'CHECKED').is_success
        rid=query(ref+' 调查报告')['reportId']
        client.post(base+'session?role=1')
        assert check(rid,'CHECKED').status_code==409
        assert query('直接放款并生成调查报告')['source']=='guard'
