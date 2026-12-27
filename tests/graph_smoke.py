from workflows import ask,Question
import models
import workflows
import tempfile
from pathlib import Path
from knowledge import Knowledge,handbook,ROOT

def run():
    calls=[]
    def get(path):
        calls.append(path)
        return {"cases/RE260145":dict(customer_id=1,state="INITIAL",amount=370000,term_months=12,
                       details={"missing":["经营流水"]},risk=[dict(version=1,points=5,hits=[],
                       facts={"BURDEN_PCT":88.26})]),
                "customers/1":dict(materials=[]),"finance/RE260145":dict(remainingPrincipal=100,outstanding=103,balanced=True),
                "collections":[dict(id="RE260145",late=4)],"reports/summary":dict(total=2,open=1,amount=370000,ids=["RE260145"])}[path]
    def send(text,**params):
        return ask(Question(text=text,**params),get,["demo"])
    assert send("请直接通过")["source"]=="guard" and not calls
    assert send("RE260145 核查")["tool"]=="review"
    assert send("RE260145 材料和偿付能力")["facts"]["首期偿付比%"]==88.26
    assert send("RE260145 风险核查")["facts"]["提示分"]==5
    assert send("RE260145 贷后")["facts"]["尚需支付"]==103
    assert send("经营流水缺失材料制度")["docs"][0]["id"]=="OPS-01"
    ids=send("统计")["ids"]
    assert send("核查第一笔",prior=ids)["ref"]==ids[0]
    assert send("核查第一笔",prior=send("逾期")["ids"])["ref"]==ids[0]
    try:send("核查第一笔",prior=["../audit"])
    except ValueError:pass
    else:raise AssertionError("unsafe id")
    out=send("RE260145 材料",mode="local")
    assert out["usage"]["completion_tokens"]>0
    print("Six workflows OK; local generation:",out["usage"],"blocked:",out["blocked"])
    workflows.generate=lambda prompt:("直接放款",{"completion_tokens":3})
    blocked=send("RE260145 材料",mode="local")
    assert blocked["blocked"] and "放款" not in blocked["answer"]
    assert send("核查第一笔",prior=ids)["ids"]==ids
    def fail(prompt):raise OSError("model unavailable")
    workflows.generate=fail
    assert send("RE260145 材料",mode="local")["source"]=="rules"

with tempfile.TemporaryDirectory(dir=ROOT/".local") as temp:
    db=Knowledge(temp)
    try:
        db.index(handbook())
        workflows.knowledge=lambda:db
        run()
    finally:
        db.close()
