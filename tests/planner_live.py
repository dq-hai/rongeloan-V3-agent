import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v3'))
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as folder:
    os.environ['DATA_DIR']=folder
    from server.main import app
    with TestClient(app,headers={'X-Lab':'1'}) as client:
        client.post('/api/v3/session')
        for text in ['查询最新一笔申请的客户档案、审批记录和还款计划','全面核查 RE260145','同时查产品列表和系统设置','查询当前风控策略、策略列表并回放版本1','核查 RE260145 的材料和风险分析','查客户编号 KH00001 的历史贷款，并核对最近一笔的客户档案和还款记录']:
            response=client.post('/api/v3/ask',json=dict(text=text,mode='local' if text.startswith('同时') else 'planner'))
            response.raise_for_status()
            a=response.json()
            d=a['orchestration']
            print(text,d['decisions'],d['completed'],a['warnings'],a['ms'])
            assert a['model'] and d['tokens'] and d['calls'] and not d['fallback']
            assert all(c['status']=='完成' for c in d['calls'])
            assert set(d['skipped'])<={'还款账务'}
            if '最新一笔申请' in text:
                assert {'申请详情','客户档案','最近申请'}<=set(d['completed'])
                assert any(p['title']=='审批记录' for p in a['sections'])
