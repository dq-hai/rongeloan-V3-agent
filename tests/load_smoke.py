"""Loopback only. Collect JVM and database counters, then compare identical paginated reads."""
import concurrent.futures as futures
import json,os,math,secrets,time,re
from urllib.request import Request
from urllib.error import HTTPError
from backend_smoke import ROOT,http,check
from db_smoke import instance,migrate

def exercise(base):
    def get(path,headers=None,data=None):
        req=Request(base+path,data,headers or {})
        with http.open(req,timeout=15) as res:return res.read()
    try:get('/internal/metrics')
    except HTTPError as e:assert e.code==403
    else:raise AssertionError('metrics exposed')
    def sample():
        raw=get('/internal/metrics',{'X-Metrics-Key':os.environ['RONG_METRICS_KEY']}).decode()
        def metric(key,label=''):
            return [float(l.split()[-1]) for l in raw.splitlines()
                if re.split('[{ ]',l)[0]==key and label in l]
        result={k:sum(metric(k)) for k in ['jvm_threads_live_threads','jvm_gc_pause_seconds_count',
          'jvm_gc_pause_seconds_sum','jvm_gc_pause_seconds_max','hikaricp_connections_acquire_seconds_sum',
          'hikaricp_connections_acquire_seconds_count','hikaricp_connections_timeout_total']}
        result['heap_MiB']=round(sum(metric('jvm_memory_used_bytes','area="heap"'))/1048576,2)
        assert result['heap_MiB']>0 and result['jvm_threads_live_threads']>0 and result['hikaricp_connections_acquire_seconds_count']>0, result
        return result
    login=get('/api/v3/identity/admin/login',{'Content-Type':'application/json'},json.dumps({
        'username':'900001','password':os.environ['RONG_BOOTSTRAP_PASSWORD']}).encode())
    auth={'Authorization':'Bearer '+json.loads(login)['token']}
    sql(f"""USE {name};
        INSERT INTO audit_log(actor_id,request_id,action,target_id,result)
          SELECT 1,CONCAT('load-',a.n*1000+b.n),'fixture','case','OK'
          FROM (WITH RECURSIVE rows1(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM rows1 WHERE n<20) SELECT * FROM rows1) a
          CROSS JOIN (WITH RECURSIVE rows2(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM rows2 WHERE n<1000) SELECT * FROM rows2) b;
        ANALYZE TABLE audit_log;""")
    def read(_):
        start=time.perf_counter()
        data=json.loads(get('/api/v3/desk/logs?q=load-10000&requestId=load-10000&page=1&size=20',auth))
        assert data['total']==1
        return (time.perf_counter()-start)*1000
    def run(workers):
        with futures.ThreadPoolExecutor(workers) as pool:
            start=time.perf_counter()
            vals=sorted(pool.map(read,range(60)))
            elapsed=time.perf_counter()-start
        return dict(workers=workers,requests=len(vals),errors=0,rps=round(len(vals)/elapsed,2),
            p95_ms=round(vals[math.ceil(.95*len(vals))-1],2),p99_ms=round(vals[-1],2))
    info={'records':20000,'warmup':10,'start':sample()}
    for i in range(10):read(i)
    info['load']=[run(n) for n in (1,4,8)]
    info['end']=sample()
    info['queries']=sql(f"""SELECT LEFT(DIGEST_TEXT,115),COUNT_STAR,ROUND(AVG_TIMER_WAIT/1e9,3),
        ROUND(MAX_TIMER_WAIT/1e9,3),SUM_ROWS_EXAMINED FROM performance_schema.events_statements_summary_by_digest
        WHERE SCHEMA_NAME='{name}' AND DIGEST_TEXT LIKE '%audit_log%' AND COUNT_STAR>=10 ORDER BY SUM_TIMER_WAIT DESC LIMIT 4""")
    info['indexed']=sql(f"EXPLAIN SELECT * FROM {name}.audit_log WHERE request_id='load-10000'")
    info['substring']=sql(f"EXPLAIN SELECT * FROM {name}.audit_log WHERE LOCATE('load-10000',request_id)>0")
    print(json.dumps(info,ensure_ascii=False),flush=True)
    label=os.getenv('RONG_RUN_LABEL','before')
    assert label in ('before','after')
    (ROOT/'docs'/('load-'+label+'.json')).write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':
    with instance() as (port,sql,_,_):
        name=migrate(port,sql,False)
        os.environ.update(RONG_BOOTSTRAP_USER='900001',RONG_BOOTSTRAP_PASSWORD=secrets.token_hex(24),
                          RONG_METRICS_KEY=secrets.token_hex(32))
        check('prod',exercise)
