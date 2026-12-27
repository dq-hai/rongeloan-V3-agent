import tempfile,time,statistics,concurrent.futures
from pathlib import Path
from fastapi.testclient import TestClient
from server import core
from server.main import app
def run():
    with tempfile.TemporaryDirectory() as tmp:
        core.DB=Path(tmp)/'bench.sqlite'
        core.init()
        rows=core.read()[1]
        with core.connect(True) as db:
            db.execute('DELETE FROM cases')
            db.executemany('INSERT INTO cases VALUES (?,?)',((f'RE{400000+i}',core.dump({**rows[i%len(rows)],'id':f'RE{400000+i}'})) for i in range(10000)))
        core.snapshot.cache_clear()
        t=time.perf_counter()
        assert len(core.read()[1])==10000
        print('load 10000 ms',round((time.perf_counter()-t)*1000,1))
        with TestClient(app,headers={'X-Lab':'1'}) as c:
            c.post('/api/v3/session')
            for path in ['workspace','cases?stage=open&q=RE40','replay']:
                def visit(i):
                    start=time.perf_counter()
                    url='/api/v3/'+path
                    r=c.post(url,json={'limit':40,'ratio':45,'months':12}) if path=='replay' else c.get(url)
                    assert r.status_code==200
                    return (time.perf_counter()-start)*1000
                visit(0)
                with concurrent.futures.ThreadPoolExecutor(4) as pool:
                    times=sorted(pool.map(visit,range(40)))
                print(path,'4 concurrent, 40 requests. p50 / p95 ms',round(statistics.median(times),1),round(times[37],1))
if __name__=='__main__':run()
