"""Business regression against a new database and temporary upload path."""
import os,secrets,json,tempfile,uuid
from pathlib import Path
from urllib.request import Request
from urllib.error import HTTPError
from backend_smoke import http, check,ROOT
from db_smoke import instance,migrate

def run(base):
    def api(path,data=None,user="",expected=200,method=None,rid=None):
        headers={"Content-Type":"application/json","X-Request-ID":rid or str(uuid.uuid4())}
        if user:headers["Authorization"]="Bearer "+user
        body=None
        if isinstance(data,bytes):
            headers["Content-Type"]="multipart/form-data; boundary=boundary"
            body=b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n'+data+b'\r\n--boundary--\r\n'
        elif data is not None:body=json.dumps(data).encode()
        try:
            r=http.open(Request(base+"/api/v3/"+path,body,headers,method=method),timeout=15)
        except HTTPError as e:r=e
        with r:
            raw=r.read()
            if r.status!=expected: raise AssertionError((path,r.status,expected,raw[:140] if r.status>=400 else ""))
            return raw if r.headers.get_content_type()=="application/octet-stream" else json.loads(raw)
    admin=api("identity/admin/login",{"username":"900001","password":os.environ["RONG_BOOTSTRAP_PASSWORD"]})["token"]
    credentials={"ADMIN":["900001",os.environ["RONG_BOOTSTRAP_PASSWORD"]]}
    def staff(role):
        pw=secrets.token_hex(12)
        name=api("identity/auth/register",{"name":"测试"+role,"password":pw})["username"]
        credentials.setdefault(role,[name,pw])
        uid=next(x["id"] for x in api("staff",user=admin) if x["username"]==name)
        api("staff/"+str(uid),{"role":role,"departmentId":1,"status":"ACTIVE"},admin,method="PUT")
        return api("identity/admin/login",{"username":name,"password":pw})["token"]
    account=staff("ACCOUNT")
    customer=dict(name="测试客户",city="成都",shop="经营",occupation="商户",birth="1990-05-20",
        contacts=[dict(name="联系人",phone="13900008888")],tags=["客户"],assets=500000,liabilities=35000,scores=[.2,.6,.9])
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as executor:
        copies=list(executor.map(lambda _:api("customers",customer,account,rid="same-key"),range(6)))
    receipt=copies[0]
    assert all(r==receipt for r in copies)
    assert api("customers",customer,account,rid="same-key")==receipt
    api("customers",{**customer,"assets":1},account,409,rid="same-key")
    cid=receipt["id"]
    path=f"customers/{cid}"
    other=staff("ACCOUNT")
    api(path,user=other,expected=403)
    assert api("customers",user=other)["total"]==0
    assert api("customers",user=account)["total"]==1
    customer.update(version=1,assets=600000)
    api(path,customer,account,method="PUT")
    api(path,customer,account,409,"PUT")
    png=(ROOT/"v3/tests/example.png").read_bytes()
    record=api(path+"/materials",png,account)
    file=path+"/materials/"+record["id"]
    assert api(file,user=account)==png
    api(file,user=other,expected=403)
    api(path+"/materials",b"fake file header",account,422)
    current=api(path,user=account)
    assert current["version"]==2 and len(current["changes"])==2
    assert current["profile"]["contacts"][0]["phone"]=="****8888"
    assert current["profile"]["assets"]==600000 and len(current["materials"])==1
    print("Customers, history, scoped attachments, optimistic versioning, duplicate writes OK",flush=True)

    product=staff("PRODUCT")
    p=dict(name="测试信用贷",minAge=18,maxAge=80,minAmount=1000,maxAmount=300000,
        rate=4.5,fee=.3,minTerm=1,maxTerm=36,category="经营",active=True,
        methods=["等额本金","先息后本","等额本息","到期一次性还本付息"])
    api("products",p,account,403)
    pid=api("products",p,product)["id"]
    pp=f"products/{pid}"
    api(pp,dict(p,active=False,version=1),product,method="PUT")
    assert api(pp,user=account)["active"] is False
    api(pp,dict(p,rate=8,version=1),product,409,"PUT")
    api(pp,dict(p,rate=6,version=2),product,method="PUT")
    assert api(pp+"?version=1",user=account)["rate"]==4.5
    assert api(pp,user=account)["rate"]==6
    print("Role-controlled product creation, suspension, revision conflicts, historical price OK",flush=True)

    initial=staff("INITIAL")
    reviewer=staff("REVIEW")
    request=dict(customer=cid,product=pid,amount=150000,term=6,income=30000,debt=1000,
        months=48,purpose="测试",missing=[],consent=True,method="等额本金",draft=True)
    draft=api("cases",request,account)
    assert draft["state"]=="DRAFT"
    def step(case,version,action,token,status=200,**args):
        return api("cases/"+case+"/events",dict(action=action,version=version,note="已核对",confirm=True,**args),token,status)
    assert step(draft["id"],1,"撤销",account)["state"]=="WITHDRAWN"
    draft=api("cases",request,account)
    case=draft["id"]
    assert step(case,1,"提交",account)["state"]=="INITIAL"
    step(case,2,"补件",initial,403,supplementText="经营流水")
    api("settings",dict(approvalEnabled=True,defaultPageSize=20,version=1),admin,method="PUT")
    step(case,2,"补件",initial,supplementText="经营流水")
    step(case,3,"补齐",account,422)
    api(path+"/materials?caseId="+case,png,account)
    assert step(case,3,"补齐",account)["state"]=="INITIAL"
    print("Draft, withdrawal, consent, approval switch, requested supplement and attachment OK",flush=True)
    uid=api("identity/me",user=initial)["id"]
    step(case,4,"分派",reviewer,assignee=uid)
    step(case,5,"提交复核",initial)
    step(case,5,"提交复核",initial,409)
    step(case,6,"复核通过",initial,403)
    staff_uid=f"staff/{uid}"
    api(staff_uid,dict(role="REVIEW",departmentId=1,status="ACTIVE"),admin,method="PUT")
    # The same initial officer must stay ineligible after a role change.
    pw2=secrets.token_hex(16)
    code=api(staff_uid+"/reset-token",{},admin)["token"]
    api("identity/auth/reset-password",dict(token=code,newPassword=pw2))
    username=next(r["username"] for r in api("staff",user=admin) if r["id"]==uid)
    switched=api("identity/admin/login",dict(username=username,password=pw2))["token"]
    step(case,6,"复核通过",switched,403)
    step(case,6,"复核通过",reviewer,422,approvedAmount=200000)
    assert step(case,6,"复核通过",reviewer,approvedAmount=120000,loanTerm=2)["state"]=="CONTRACT"
    api(pp,dict(p,rate=8,version=3),product,method="PUT")
    detail=api("cases/"+case,user=account)
    assert detail["product"]["rate"]==6 and detail["amount"]==150000 and detail["approved_amount"]==120000
    assert len(detail["events"])==6
    print("Assignment, stale version, separate reviewer across role changes, approval, historic terms OK",flush=True)

    for method in p["methods"]:
        result=api("quote",dict(amount=100000,term=12,product=dict(rate=6,fee=.5,method=method)),account)
        assert result["fee"]==500 and result["plan"][-1]["left"]==0
    print("Four repayment APIs OK",flush=True)

    risk=staff("RISK")
    rules=[dict(code="LIMIT",field="AMOUNT",op="GE",threshold=120000,points=5,enabled=True,reason="金额提示")]
    sr="risk/strategies"
    api(sr,rules*2,risk,422)
    api(sr,rules,account,403)
    assert api(sr,rules,risk)["id"]==1
    assert api(sr+"/1/replay",user=risk)["groups"]["added"]==[case]
    api(sr+"/1/publish",dict(previous=0,confirm=True),risk)
    assert api("cases/"+case,user=account)["state"]=="CONTRACT"
    ev=api("risk/cases/"+case+"/evaluate",{},risk)
    assert ev["report"]["points"]==5 and ev["report"]["hits"][0]["actual"]==150000
    assert api("risk/alerts",user=risk)[0]["id"]==ev["id"]
    customer_risk=f"risk/customers/{cid}"
    api(customer_risk,dict(action="REVIEW",note="已复核",evaluationId=ev["id"],version=2),risk)
    assert api("risk/alerts",user=risk)==[]
    assert api(customer_risk,user=risk)[0]["action"]=="REVIEW"
    api(customer_risk,dict(action="FREEZE",note="测试",version=3),risk)
    api("cases",dict(request,draft=False),account,403)
    api(customer_risk,dict(action="UNFREEZE",note="测试",version=4),risk)
    api(customer_risk,dict(action="WATCH",note="测试",version=5),risk)
    extra=api("cases",dict(request,draft=False,amount=100000),account)["id"]
    third=api("cases",dict(request,draft=False,amount=200000),account)["id"]
    criteria=[dict(rules[0],threshold=200000),dict(rules[0],code="LOW",op="LE",threshold=100000)]
    assert api(sr,criteria,risk)["id"]==2
    groups=api(sr+"/2/replay",user=risk)["groups"]
    assert groups["added"]==[extra] and groups["removed"]==[case] and groups["kept"]==[third],groups
    api(sr+"/2/publish",dict(previous=0,confirm=True),risk,409)
    api(sr+"/2/publish",dict(previous=1,confirm=True),risk)
    snapshot=api("risk/cases/"+third,user=risk)[0]["report"]
    assert snapshot["version"]==1 and snapshot["facts"]["OTHER_OPEN"]==2 and snapshot["facts"]["WATCH"]==1
    assert api("cases/"+case,user=account)["state"]=="CONTRACT"
    print("Risk rules, score explanation, scoped alerts and replay groups, publication conflicts OK",flush=True)

    finance=staff("FINANCE")
    post=staff("POST")
    manager=staff("MANAGER")
    fund="finance/"+case
    req=dict(version=7,note="模拟确认",confirm=True)
    api(fund+"/request",req,finance,403)
    assert api(fund+"/request",req,reviewer)["state"]=="FUNDING"
    def txn(action,v,ref,amount,expected=200,rid=None,**kwargs):
        return api(fund+"/"+action,dict(version=v,reference=ref,amount=amount,confirm=True,**kwargs),finance,expected,rid=rid)
    txn("disburse",8,"F-1",150000,422)
    funded=txn("disburse",8,"F-1",120000,rid="disburse-one")
    assert txn("disburse",8,"F-1",120000,rid="disburse-one")==funded
    result=api(fund,user=account)
    assert len(result["plan"])==2 and len(result["ledger"])==1 and result["balanced"]
    assert result["outstanding"]==120900 and result["funded"]==120000
    summary=api("reports/summary",user=account)
    assert summary["fundedCount"]==summary["activeCount"]==summary["borrowerCount"]==1
    assert summary["fundedAmount"]==summary["remainingPrincipal"]==120000
    assert api("reports/summary",user=other)["fundedAmount"]==0
    print("Funding request, dual control, historical rate, one issuance OK",flush=True)
    txn("repay",9,"R-1",50,rid="partial-one")
    txn("repay",9,"R-1",100,409,rid="partial-one")
    txn("repay",10,"R-1",100,409)
    result=api(fund,user=account)
    assert result["outstanding"]==120850 and result["netPaid"]==50 and result["balanced"]
    sql(f"UPDATE {name}.installment SET due_date=CURRENT_DATE-INTERVAL 5 DAY WHERE case_id='{case}' AND period_no=1")
    tasks=api("collections",user=post)
    assert api("reports/summary",user=account)["overdueCount"]==1
    assert tasks[0]["late"]==5 and tasks[0]["overdue_amount"]==60550
    from datetime import date
    fields=dict(note="预约回访",nextContact=str(date.today()),promisedOn=str(date.today()))
    cp="collections/"+case
    api(cp,dict(fields,version=0,assignee=api("identity/me",user=post)["id"]),manager)
    api(cp,dict(fields,version=1),post)
    assert len(api(cp,user=post))==2 and api("collections",user=post)[0]["late"]==5
    def preview(user,text):
        result=api("ask",dict(text=text,mode="rules"),user)
        assert "proposal" not in result and result.get("action"),result
        return dict(id=result["action"]["id"],decision="CONFIRM")
    if os.getenv("RONG_TEST_AI"):
        action="agent/actions"
        follow=preview(post,f"登记跟进 {case}：已核实资料，下次联系明天")
        stale=preview(post,f"登记跟进 {case}：再次联系，下次联系后天")
        assert api(action,follow,post)["status"]=="EXECUTED"
        api(action,stale,post,409)
        assert api(cp,user=post)[0]["note"]=="已核实资料"
        print("Agent collection note and stale task rejection OK",flush=True)
    txn("settle",10,"R-2",120000,422)
    paid=txn("settle",10,"R-2",120850)
    assert paid["state"]=="SETTLED" and api("collections",user=post)==[]
    assert api(fund,user=finance)["balanced"]
    reversal=txn("reverse",11,"X-1",None,reverseId=paid["ledgerId"])
    assert api("reports/summary",user=account)["activeCount"]==1
    assert reversal["outstanding"]==120850 and reversal["state"]=="ACTIVE"
    txn("reverse",12,"X-2",None,409,reverseId=paid["ledgerId"])
    assert txn("repay",12,"R-3",120850)["state"]=="SETTLED"
    final=api(fund,user=finance)
    assert final["balanced"] and final["remainingPrincipal"]==0 and len(final["ledger"])==5
    print("Partial, delinquency, task assignment, settlement, reversal, failure rollback, reconciliation OK",flush=True)

    assert api("receipts/same-key",user=account)==receipt
    api("receipts/same-key",user=other,expected=404)
    assert api("desk",user=other)["customers"]==[]
    assert api("desk",user=admin)["cases"]==[]
    desk=api("desk",user=account)
    assert len(desk["cases"])==4 and "contacts" not in desk["customers"][0]["profile"]
    assert api("desk/logs?q=same-key",user=account)["total"]==1
    assert not api("desk/logs?q=same-key",user=other)["total"]
    print("Desk scope, history, receipts OK",flush=True)

    for v,act in enumerate(["WARNING_REQUEST","PASSWORD_RESET_REQUEST"],6):
        api(customer_risk,dict(action=act,note="仅记录申请",version=v),risk)
        assert api(customer_risk,user=risk)[0]["action"]==act
    alt=api("products",dict(p,name="未关联产品",methods=["先息后本"]),product)
    api("products/"+str(alt["id"])+"?version=1",user=product,method="DELETE")
    assert not any(r["id"]==alt["id"] for r in api("products",user=product))
    print("V1 request-only actions, product archive OK",flush=True)
    if os.getenv("RONG_TEST_AI"):
        assert api("ask",dict(text="核查"+case),account)["facts"]["申请金额"]==150000
        api("ask",dict(text="核查"+case),other,403)
        stats=api("ask",dict(text="统计"),account)
        assert stats["facts"]["申请总数"]==4
        for q,value in [("现在一共借出去多少钱","120,000.00 元"),("一共多少笔贷款","已结清 1 笔"),("多少用户","1 位")]:
            reply=api("ask",dict(text=q,mode="local"),account)
            assert value in reply["answer"] and reply["tool"]=="stats",(q,reply)
        totals=api("ask",dict(text="客户总数和放款总额",mode="planner"),account)
        assert "1 位" in totals["answer"] and "120,000.00 元" in totals["answer"] and "0.00 元" in totals["answer"],totals
        assert len(totals["orchestration"]["calls"])==2
        api("ask",dict(text="多少用户",mode="local"),finance,403)
        assert "0 位" in api("ask",dict(text="多少用户",mode="rules"),other)["answer"]
        print("Portfolio totals, scoped counts, repayment and reversal checks OK",flush=True)
        ordered=api("desk/recent",user=account)
        assert len(ordered)==4 and not api("desk/recent",user=other)
        assert ordered[0]["id"]==max(desk["cases"],key=lambda r:r["created"])["id"]
        latest=api("ask",dict(text="最新一笔贷款申请是什么",mode="local"),account)
        assert latest["ref"]==ordered[0]["id"] and latest["tool"]=="lookup"
        assert not api("ask",dict(text="最新一笔贷款申请是什么"),other)["ids"]
        prior=api("ask",dict(text="最近三笔申请"),account)["ids"]
        assert len(prior)==3
        assert api("ask",dict(text="第二笔是谁的",prior=prior),account)["facts"]["申请人"]
        assert api("ask",dict(text="下一笔呢",ref=prior[1],prior=prior,topic="amount"),account)["ref"]==prior[2]
        api("ask",dict(text="第二笔金额",prior=prior),other,403)
        person=dict(text="这个人的信息给我调出来",ref=prior[1],mode="local")
        card=api("ask",person,account)
        assert card["tool"]=="profile" and card["facts"]["所在城市"]==customer["city"]
        assert card["facts"]["申请人"]==customer["name"] and "contacts" not in card
        api("ask",person,other,403)
        api("ask",person,finance,403)
        print("Customer profile from case, department and customer.read restrictions OK")
        def query(q,user=account,**kwargs):
            a=api("ask",dict(text=q,mode="rules",**kwargs),user)
            assert a["tool"]=="data",(q,a.get("answer"))
            return a
        assert query("搜索客户 测试客户")["customer"]==cid
        assert query("客户编号 "+current["code"])["customer"]==cid
        assert query("他的贷款记录",customer=cid)["ids"]==[r["id"] for r in ordered]
        assert len(query("工作台清单")["rows"])==4
        assert query("联系方式",customer=cid)["facts"]["联系人（脱敏）"]==["****8888"]
        assert query("资产和负债总额",customer=cid)["facts"]["资产（元）"].startswith("600000")
        assert len(query("档案变更历史",customer=cid)["rows"])==2
        assert query("审批记录",ref=case)["rows"]
        assert query("最新一笔贷款申请的审批记录")["ref"]==latest["ref"]
        assert query("产品列表")["rows"]
        assert query("产品详情 "+str(pid)+" 版本1")["facts"]["年利率（%）"].startswith("4.5")
        assert query("当前风控策略",risk)["facts"]["版本"]==2
        assert len(query("策略列表",risk)["rows"])>=2
        assert query("策略回放 1",risk)["facts"]["候选版本"]==1
        assert query("风险评估记录",risk,ref=third)["rows"]
        query("风险预警清单",risk)
        assert query("客户风险处理记录",risk,customer=cid)["rows"]
        assert len(query("交易明细",ref=case)["rows"])==5
        assert query("还款计划",ref=case)["rows"]
        assert query("跟进记录",post,ref=case)["rows"]
        query("贷后提醒列表",post)
        assert query("操作日志 #same-key")["facts"]["匹配数"]==1
        assert query("查询回执 same-key")["facts"]["业务编号"]==cid
        assert "开启审批" in query("系统设置")["facts"]
        assert query("我的日志")["rows"] and query("当前员工")["facts"]["姓名"]
        assert query("员工列表",admin)["rows"] and query("角色权限",admin)["rows"]
        assert query("部门列表",admin)["rows"]
        auditor=staff("AUDIT")
        assert query("审计日志 #same-key",auditor)["rows"]
        for q in ("员工列表","角色权限","审计日志","策略列表","风险预警清单","跟进记录"):
            api("ask",dict(text=q,ref=case),account,403)
        api("ask",dict(text="历史贷款",customer=cid),other,403)
        api("ask",dict(text="查询回执 same-key"),other,404)
        print("All additional read tools, role and owner restrictions OK",flush=True)
        planned_paths=set()
        def planned(text,user=account,**kwargs):
            data=api("ask",dict(text=text,mode="planner",**kwargs),user)
            flow=data.get("orchestration",{})
            assert flow.get("tokens") and not flow.get("fallback"),(text,data.get("warnings",data.get("answer")))
            assert not flow["skipped"],(text,flow["skipped"],data["warnings"])
            assert all(c["status"]=="完成" for c in flow["calls"]),(text,flow["calls"])
            planned_paths.update(c["path"] for c in flow["calls"])
            return data
        combined=planned("查询最新一笔申请的客户档案和审批记录")
        assert combined["ref"]==latest["ref"] and any(p["title"]=="审批记录" for p in combined["sections"])
        planned("客户编号 "+current["code"]+" 的历史贷款和客户档案")
        money=planned("查询材料、还款计划和交易明细",ref=case)
        assert any(p.get("facts",{}).get("识别页数")==1 for p in money["sections"])
        assert sum(c["path"]=="finance/{case}" for c in money["orchestration"]["calls"])==1
        planned("查看经营月报、产品列表和产品详情 "+str(pid))
        planned("查询当前风控策略、策略列表并回放版本1",risk)
        planned("风险评估记录和风险预警",risk,ref=third)
        planned("客户风险处理记录",risk,customer=cid)
        planned("贷后提醒列表和跟进记录",post,ref=case)
        planned("操作日志和回执 #same-key")
        planned("系统设置、当前员工和我的日志")
        planned("查询员工列表和角色权限",admin)
        planned("审计日志 #same-key",auditor)
        api("ask",dict(mode="planner",text="查询员工列表和角色权限"),account,403)
        assert len(planned_paths)==26,sorted(planned_paths)
        print("Qwen planner exercised all 26 GET templates across roles, OCR, deduplication and refusal OK",flush=True)
        print("Latest and ordinal case queries, live scope and empty lists OK")
        month=api("ask",dict(text="经营月报"),account)
        assert month["trend"] and month["facts"]["区间申请笔数"]==4
        assert sum(r["quantity"] for r in month["trend"])==4
        assert api("ask",dict(text="逾期清单"),post)["alerts"]==[]
        api("ask",dict(text="预警清单"),account,403)
        assert api("ask",dict(text="核查第一笔",prior=stats["ids"]),account)["ref"]==stats["ids"][0]
        api("ask",dict(text="核查第一笔",prior=stats["ids"]),other,403)
        assert api("ask",dict(text="制度查询"),account)["docs"]==[]
        assert api("ask",dict(text="风险 "+third),account)["facts"]["策略版本"]==1
        assert api("ask",dict(text="材料和偿付能力 "+third,mode="local"),account)["usage"]["completion_tokens"]>0
        assert api("ask",dict(text="贷后 "+case),post)["facts"]["对账一致"]
        original=api("cases/"+case,user=account)
        for choice in ("RETURNED","CHECKED"):
            report=api("ask",dict(text="请生成调查报告 "+case),account)
            assert report["facts"]["识别页数"]==1 and report["facts"]["本申请附件数"]==1
            assert len(report["report"])>=5 and "报告" in report["answer"]
            decision=dict(id=report["reportId"],decision=choice)
            api("agent/check",decision,other,404)
            assert api("agent/check",decision,account)["decision"]==choice
            api("agent/check",decision,account,409)
        assert api("cases/"+case,user=account)==original
        print("Scoped report, attached OCR, return, regenerate, confirm, duplicate rejection and unchanged loan OK")
        assert api("ask",dict(text="帮我放款"),account)["source"]=="guard"
        assert any("370000" in r["text"] for r in api("ocr",png,account))
        print("Java to Python to Java: roles, six read tools, history, Qwen3 and OCR OK",flush=True)
        edit=preview(account,"把客户 "+current["code"]+" 的职业改为店主")
        api(action,edit,other,404)
        api(action,dict(edit,value="改写"),account,422)
        receipt=api(action,edit,account)
        assert api(action,edit,account)["requestId"]==receipt["requestId"]
        updated=api(path,user=account)
        assert updated["profile"]["occupation"]=="店主" and updated["profile"]["contacts"][0]["phone"]=="****8888"
        announce=preview(admin,"将工作台公告改为系统维护测试")
        assert api(action,announce,admin)["count"]==1 and api("settings",user=admin)["announcement"]=="系统维护测试"
        api("ask",dict(text=f"下架产品 {pid}",mode="rules"),account,403)
        drop=preview(product,"把年利率超过 5% 的贷款产品全部下架")
        assert api(pp,user=product)["active"]
        cancel=preview(product,f"下架产品 {pid}")
        assert api(action,dict(cancel,decision="CANCEL"),product)["status"]=="CANCELLED"
        api(action,cancel,product,409)
        assert api(action,drop,product)["count"]==1 and not api(pp,user=product)["active"]
        assert api(action,drop,product)["duplicate"]
        assert api(action,preview(product,f"上架产品 {pid}"),product)["count"]==1
        assert api(pp,user=product)["active"]
        added=api("products",dict(p,name="批量冲突测试",rate=7),product)
        batch=preview(product,"下架所有年利率大于 5% 的贷款产品")
        assert api(action,preview(product,"下架产品 "+str(added["id"])),product)["count"]==1
        api(action,batch,product,409)
        assert api(pp,user=product)["active"]
        api("products/"+str(added["id"])+"?version=2",user=product,method="DELETE")
        print("Agent preview, ownership, field guards, profile, announcement, product, rollback and receipts OK",flush=True)

    if os.getenv("RONG_WEB_TEST"):
        import subprocess
        env={**os.environ,"WEB_ACCOUNTS":json.dumps(credentials),"WEB_BASE":base+"/api/v3"}
        for k in list(env):
            if k.startswith("RONG_") and k!="RONG_WEB_TEST":env.pop(k)
        subprocess.run([ROOT/"v3/.venv/Scripts/python.exe","-X","utf8","tests/flow.py"],cwd=ROOT/"v3",env=env,check=True)

if __name__=="__main__":
    with instance() as (port,sql,_,_), tempfile.TemporaryDirectory() as files:
        name=migrate(port,sql,False)
        os.environ.update(RONG_FILES=files,RONG_BOOTSTRAP_USER="900001",RONG_BOOTSTRAP_PASSWORD=secrets.token_hex(20))
        check("prod",run)
