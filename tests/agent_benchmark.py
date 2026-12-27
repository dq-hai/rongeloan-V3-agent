"""Warm, sequential offline API timings in a disposable demo database."""
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from fastapi.testclient import TestClient

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v3'))
with TemporaryDirectory() as folder:
    os.environ['DATA_DIR']=folder
    from server import core,main
    with TestClient(main.app,headers={'X-Lab':'1'}) as client:
        root='/api/v3/'
        client.post(root+'session?role=2').raise_for_status()
        rows=core.read()[1]
        print(len(rows),'demo applications')
        for name,question in [('investigation',rows[0]['id']+' 调查报告'),('month','经营月报'),('alerts','逾期清单')]:
            times=[]
            for i in range(21):
                start=perf_counter()
                response=client.post(root+'ask',json=dict(text=question,mode='rules'))
                response.raise_for_status()
                ms=(perf_counter()-start)*1000
                obj=response.json()
                assert obj.get({'investigation':'report','month':'trend','alerts':'alerts'}[name])
                if i:times.append(ms)
            print(name,'n=20 median %.1f ms p95 %.1f ms'%(median(times),sorted(times)[18]))
