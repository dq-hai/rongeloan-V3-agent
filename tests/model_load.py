import json,time,concurrent.futures
from pathlib import Path
import models

def run(n):
    start=time.perf_counter()
    text,usage=models.generate("只输出数字 1。测试序号 "+str(n))
    assert usage["completion_tokens"]>0
    return round(1000*(time.perf_counter()-start),1)

out={"cold_ms":run(0),"warm_ms":[run(i) for i in range(1,4)]}
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    out["four_workers_ms"]=list(pool.map(run,range(4,8)))
assert models.llm.cache_info().misses==1
with models._lock:
    start=time.perf_counter()
    try:run(8)
    except TimeoutError:out["busy_ms"]=round(1000*(time.perf_counter()-start))
    else:raise AssertionError("queue unlimited")
out["loads"]=models.llm.cache_info().misses
print(out)
(Path(__file__).resolve().parents[1]/'docs/model-load.json').write_text(json.dumps(out,indent=2),encoding='utf8')
