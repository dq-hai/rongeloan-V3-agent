"""Report sections are built from tool facts only, without generative numbers."""
from decimal import Decimal
from datetime import date, timedelta

def assemble(state):
    if state["tool"]!="investigation":return {}
    facts=state["facts"]
    if not facts.get("申请版本"):
        return {"answer":"未读取到完整的申请版本，请刷新后重试。"}
    def section(name,keys):
        return {"title":name,"items":{k:facts[k] for k in keys if k in facts}}
    parts=[
        section("申请概况",["申请","申请版本","状态","申请金额","申请期数","用途"]),
        section("材料及流水",["缺少材料","本申请附件数","识别页数","核对字段数","材料疑点","有效流水行数","流水收入合计","流水支出合计","流水净额","核查提示"]),
        section("收入、负债与风险",["申报月收入","申报月偿债额","评估时其他在贷笔数","首期偿付比%","风险核查","策略版本","核查日期","命中原因","提示分","报告差异"]),
        section("账务核对",["剩余本金","尚需支付","对账一致"])]
    notes=list(state["warnings"])+facts.get("材料疑点",[])
    if facts.get("缺少材料"):notes.append("补交"+"、".join(facts["缺少材料"]))
    if facts.get("风险核查") in (None,"没有已保存报告"):notes.append("请风控岗补充风险核查报告")
    if facts.get("报告差异"):notes.append(facts["报告差异"])
    if facts.get("对账一致") is False:notes.append("账务需人工对账")
    if not state["docs"]:notes.append("未找到适用制度，请向业务部门核实")
    return {"report":[p for p in parts if p["items"]]+[
        {"title":"制度依据","items":{"出处":[f'{d["id"]} {d["title"]} v{d["version"]} 第{d["page"]}处' for d in state["docs"]]}},
        {"title":"人工复核","items":{"待核事项":notes or ["请核实材料真实性及适用制度"]}}]}

def reminders(rows,today):
    alarms={}
    for item in rows:
        due=item.get("due")
        late=item.get("late",0)
        next_day=item.get("next_contact")
        promise=item.get("promised_on")
        reasons=[]
        if late>0:reasons.append(f"逾期 {late} 天")
        elif due and due<=str(today+timedelta(days=7)):reasons.append("应还日 "+due)
        if next_day and next_day<=str(today):reasons.append("跟进到期")
        if promise and promise<=str(today):reasons.append("承诺日已到")
        if reasons:
            alarms[item["id"]]={"id":item["id"],"reason":"，".join(reasons),"days":late,
                           "draft":"您好，请核对合同还款计划和最近的到账记录。如已办理，请联系经办人核实。"}
    return sorted(alarms.values(),key=lambda x:(-x["days"],x["id"]))

def period(report,text):
    today=date.fromisoformat(report['today'])
    count=1 if "日报" in text else 30 if "月报" in text else 7
    if count==30:count=today.day
    if count==7 and "周报" in text:count=today.weekday()+1
    by_day={int(row["dayIndex"]):row for row in report["days"]}
    result=[]
    amount=Decimal(0)
    for i in reversed(range(count)):
        day=today-timedelta(days=i)
        row=by_day.get((day-date(1970,1,1)).days,{})
        volume=Decimal(str(row.get("volume",0)))
        result.append(dict(day=str(day),quantity=int(row.get("quantity",0)),amount=format(volume,".2f")))
        amount+=volume
    return {"统计区间":result[0]["day"]+" 至 "+str(today),"区间申请笔数":sum(x["quantity"] for x in result),
            "区间申请金额":format(amount,".2f")},result
