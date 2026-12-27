"""Deterministic supervisor tests. No external database or model needed."""
import threading
import workflows as w
from fastapi import HTTPException
from time import perf_counter

class Index:
    def search(self,q,scopes):
        assert scopes==["demo"]
        return []
w.knowledge=lambda:Index()
ref="RE123456"
barrier=threading.Barrier(3,timeout=5)
calls=[]
def tools(path):
    calls.append(path)
    if path.startswith("cases/"):
        if len(calls)<=3:barrier.wait()
        return dict(version=1,state="INITIAL",customer_id=42,amount=12000,term_months=3,
                    details={"missing":["合同"],"income":1000,"debt":300},risk=[])
    if path=="customers/42":return dict(materials=[])
    raise AssertionError(path)

start=perf_counter()
r=w.ask(w.Question(text="综合调查 "+ref),tools,["demo"])
assert len(r["report"])==5 and "待核事项" in r["report"][-1]["items"]
assert r["plan"]==["review","materials","risk","policy"]
assert r["facts"]["申请金额"]==12000 and r["facts"]["风险核查"]=="没有已保存报告"
print("Parallel barrier passed",r["steps"],round((perf_counter()-start)*1000),"ms")
assert w.ask(w.Question(text="自动放款 "+ref),tools,["demo"])["source"]=="guard"
def broken(path):raise TimeoutError()
assert w.ask(w.Question(text="风险 "+ref),broken,["demo"])["warnings"]
def denied(path):raise HTTPException(403)
try:w.ask(w.Question(text="综合调查 "+ref),denied,["demo"])
except HTTPException as e:assert e.status_code==403
else:raise AssertionError("permissions swallowed")
print("Guard, timeout, permission propagation OK")
def saved(path):
    return dict(amount=5000,details=dict(income=8000,debt=2000),risk=[dict(version=4,points=0,hits=[],
        facts=dict(AMOUNT=6000,OTHER_OPEN=2,BURDEN_PCT=39))])
facts=w.risk(saved,ref)[0]
assert facts["评估时其他在贷笔数"]==2 and "未命中" in facts["风险核查"] and "报告差异" in facts
print("Saved vs absent risk report OK")
