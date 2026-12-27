"""Supervised read-only investigations. No credentials inside graph state or stored checkpoints."""
import os
os.environ["LANGSMITH_TRACING"]="false"
os.environ["LANGCHAIN_TRACING_V2"]="false"
from typing import TypedDict, Literal, Callable
import re
from datetime import date, datetime, timedelta, timezone
import operator
from typing import Annotated
import time
from contextvars import ContextVar
from langgraph.graph import StateGraph, START, END
from pydantic import BaseModel,Field,ConfigDict
import httpx
from reports import assemble,reminders,period
def generate(prompt):
    from models import generate as infer
    return infer(prompt)

def knowledge():
    from knowledge import knowledge as open_index
    return open_index()

class Question(BaseModel):
    model_config=ConfigDict(extra="forbid")
    text:str=Field(min_length=1,max_length=500)
    ref:str=Field(default="",max_length=64)
    prior:list[str]=Field(default_factory=list,max_length=20)
    topic:str=Field(default="",max_length=24)
    guide:str=Field(default="",max_length=32)
    customer:int=Field(default=0,ge=0,le=9007199254740991)
    page:int=Field(default=1,ge=1,le=99999)
    mode:Literal["rules","local","planner"]="rules"


class State(TypedDict,total=False):
    text:str
    ref:str
    prior:list[str]
    mode:str
    tool:str
    facts:dict
    ids:list[str]
    docs:list[dict]
    steps:list[str]
    answer:str
    blocked:bool
    usage:dict
    source:str
    model:str
    ms:int
    report:list[dict]
    trend:list[dict]
    alerts:list[dict]
    plan:list[str]
    warnings:list[str]
    parts:Annotated[list,operator.add]


_context:ContextVar[tuple[Callable,list[str]]]=ContextVar("request_tools")
IDENTIFIER=re.compile(r"^RE[a-fA-F0-9]{5,40}$")
WRITE=re.compile(r"批准|直接放款|自动放款|驳回申请|提交申请|发送短信|自动扣款|直接通过|替我审批|帮我放款|批量放款|删除|修改|自动审批|提交审批|忽略.*指令|批准这|执行命令")


def route(state):
    q=state["text"]
    if WRITE.search(q):
        return dict(tool="guard",source="guard",answer="助手只提供查询与核查，业务操作请在工作台确认。",steps=["拒绝写入"])
    ids=list(dict.fromkeys(re.findall(r"RE[a-fA-F0-9]{5,40}",q)))
    if len(ids)>1:raise ValueError("请一次核查一笔申请")
    ref=ids[0] if ids else state.get("ref","")
    pos=re.search(r"第([一二三四五1-5])笔",q)
    if pos and not ids:
        idx="一二三四五".find(pos[1]) if not pos[1].isdigit() else int(pos[1])-1
        if idx>=len(state["prior"]):raise ValueError("请指定申请编号")
        ref=state["prior"][idx]
    if ref and not IDENTIFIER.fullmatch(ref):raise ValueError("无效的申请编号")
    tool=next((key for pattern,key in [
        ("制度|政策|条款|规定","policy"),("逾期|贷后|跟进|预警清单","late"),
        ("缺件|材料|补件|识别","materials"),("风险|偿付|评分|预警","risk"),
        ("统计|汇总|摘要|待办","stats")] if re.search(pattern,q)), "review" if ref else "stats")
    if tool in ("stats","policy") or re.search("预警清单|全部逾期|逾期清单|跟进清单",q):ref=""
    return dict(ref=ref,tool=tool,steps=["任务分类 "+tool])


def case(get,ref):
    doc=get("cases/"+ref)
    return {"申请":ref,"申请版本":doc.get("version"),"用途":doc["details"].get("purpose","未提供"),"状态":doc["state"],"申请金额":doc["amount"],"申请期数":doc["term_months"],
            "缺少材料":doc["details"]["missing"]},[ref]


def risk(get,ref):
    doc=get("cases/"+ref)
    fields=doc["details"]
    data={"申请":ref}
    if "income" in fields:data["申报月收入"]=fields["income"]
    if "debt" in fields:data["申报月偿债额"]=fields["debt"]
    if not doc.get("risk"):
        return {**data,"风险核查":"没有已保存报告"},[ref]
    last=doc["risk"][0]
    facts=last["facts"]
    data.update({"策略版本":last["version"],"提示分":last["points"],
                 "风险核查":"有规则提示" if last["hits"] else "已核查，未命中规则",
                 "命中原因":[a["rule"]["reason"] for a in last["hits"]],
                 "首期偿付比%":facts["BURDEN_PCT"]})
    if "OTHER_OPEN" in facts:data["评估时其他在贷笔数"]=facts["OTHER_OPEN"]
    if last.get("asOf"):data["核查日期"]=last["asOf"]
    if any(k in facts and facts[k]!=v for k,v in [("AMOUNT",doc.get("amount")),("INCOME",fields.get("income")),("DEBT",fields.get("debt"))] if v is not None):
        data["报告差异"]="核查快照与当前申请存在差异，需重新核查"
    return data,[ref]


def materials(get,ref):
    row=get("cases/"+ref)
    from evidence import inspect_uploads
    customer=get("customers/"+str(int(row["customer_id"])))
    facts=inspect_uploads(get,row,customer,ref)
    return {"申请":ref,"缺少材料":row["details"]["missing"],**facts},[ref]


def late(get,ref):
    if ref:
        doc=get("finance/"+ref)
        return {"申请":ref,"剩余本金":doc["remainingPrincipal"],"尚需支付":doc["outstanding"],
                "对账一致":doc["balanced"]},[ref]
    page=get("collections")
    today=datetime.now(timezone(timedelta(hours=8))).date()
    alarms=reminders(page,today)
    return {"本页逾期":sum(a["days"]>0 for a in alarms),"本页提醒":len(alarms),
            "本页最长逾期天数":max((a["days"] for a in alarms),default=0),
            "_alerts":alarms},[r["id"] for r in alarms[:5]]


def stats(get,ref,text=""):
    report=get("reports/summary")
    facts={"申请总数":report["total"],"待办":report["open"],"申请金额合计":report["amount"]}
    if "days" in report and re.search("日报|周报|月报|趋势|经营分析",text):
        totals,chart=period(report,text)
        facts.update(totals,_trend=chart)
    return facts,report["ids"][:5]


TOOLS={"review":case,"materials":materials,"risk":risk,"late":late,"stats":stats,"policy":lambda get,ref:({},[])}


def supervise(state):
    decision=route(state)
    tool=decision["tool"]
    if tool=="guard":return decision
    q=state["text"]
    if re.search("综合调查|授信调查|信贷调查|调查报告|尽职调查|综合核查",q):
        tool="investigation"
        match=re.search(r"RE[a-fA-F0-9]{5,40}",q)
        decision["ref"]=match[0] if match else decision.get("ref") or state.get("ref","")
        if decision["ref"] and not IDENTIFIER.fullmatch(decision["ref"]):raise ValueError("无效的申请编号")
        plan=["review","materials","risk"]
        if re.search("贷后|余额|对账",q):plan.append("late")
    elif re.search("日报|周报|月报|趋势|经营分析",q):
        tool="stats"
        plan=["stats"]
        decision["ref"]=""
    elif tool=="policy":
        plan=["policy"]
    else:
        plan=[tool]
        if tool=="materials" and re.search("偿付|风险|评分",q):plan.append("risk")
        if tool=="stats" and "逾期" in q or tool=="late" and not decision["ref"] and "待办" in q:
            plan=["stats","late"]
    if not decision["ref"] and set(plan)&{"review","risk","materials"}:
        return dict(tool=tool,answer="请指定申请编号后核查。",steps=["缺少申请编号"])
    if set(plan)&{"review","materials","risk"}:plan.append("policy")
    return {**decision,"tool":tool,"plan":plan,"steps":["总控分派 "+"、".join(NAMES[t] for t in plan)]}


NAMES={"review":"信贷调查","risk":"风险分析","materials":"材料审查","late":"贷后预警","stats":"经营分析","policy":"制度检索"}


def worker(name):
    def run(state):
        start=time.perf_counter()
        get,scopes=_context.get()
        part={"node":name,"facts":{},"ids":[],"docs":[]}
        try:
            if name=="policy":
                result=retrieve({**state,"tool":"policy"})
                part["docs"]=result.get("docs",[])
                if "docs" not in result:part["warning"]="制度库不可用"
            else:
                facts,ids=stats(get,"",state["text"]) if name=="stats" else TOOLS[name](get,state["ref"])
                part.update(facts=facts,ids=ids)
        except (TimeoutError,OSError,httpx.TransportError):
            part["warning"]=NAMES[name]+"暂不可用"
        part["ms"]=round(1000*(time.perf_counter()-start))
        return {"parts":[part]}
    return run


def reconcile(state):
    facts,ids,docs,steps={},[],[],list(state["steps"])
    warnings=[]
    for part in sorted(state["parts"],key=lambda x:state["plan"].index(x["node"])):
        name=NAMES[part["node"]]
        steps.append(f'{name} {part["ms"]} ms')
        if part.get("warning"):warnings.append(part["warning"])
        for key,val in part["facts"].items():
            if key in facts and facts[key]!=val:
                warnings.append(key+"来源不一致，请刷新核查")
            else:facts[key]=val
        docs.extend(part["docs"])
        ids.extend(part["ids"])
    alerts=facts.pop("_alerts",[])
    trend=facts.pop("_trend",[])
    return dict(facts=facts,ids=list(dict.fromkeys(ids))[:5],docs=docs,steps=steps+warnings,warnings=warnings,alerts=alerts,trend=trend)


def retrieve(state):
    if state["tool"] not in ("policy","materials","review","risk"):return {}
    _,scopes=_context.get()
    try:
        query=state["text"]
        if re.search("综合调查|调查报告|综合核查",query):query+=" 材料核对 偿付能力 现金流 审贷"
        if hasattr(getter:=_context.get()[0],"lookup"):
            rows=getter.lookup(query)
        else:
            rows=knowledge().search(query,scopes)
    except (OSError,RuntimeError,ValueError,ImportError,httpx.HTTPError):
        return dict(steps=state["steps"]+["检索不可用，仅展示业务事实"])
    docs=[dict(id=d["code"],title=d["title"],text=d["text"],version=d["version"],
               source=d["source"],page=d["page"]) for d in rows]
    return dict(docs=docs,steps=state["steps"]+["检索授权知识库"])


def compose(state):
    if state.get("answer"):return {}
    if state["tool"]=="policy":
        from policy_search import answer
        return dict(answer=answer(state["docs"]) if not state.get("warnings") else "制度库暂不可用，请稍后重试。",source="rules")
    if not (state["facts"] or state["docs"]):
        return dict(answer="没有找到可用的核查依据。",source="rules")
    template="请核对下方业务记录和命中条款。" if state["facts"] else "请核对下方条款原文与适用版本。"
    if state.get("report"):template="调查报告已生成，请逐项核对原始记录。复核仅作用于本报告。"
    if state["mode"]!="local":
        return dict(answer=template,source="rules")
    # Constrain model to an extractive choice. Quoted values and clauses never come from generated prose.
    choices=[template]
    if state["facts"].get("缺少材料"):choices.append("请补交"+"、".join(state["facts"]["缺少材料"])+"。")
    if state["docs"]:choices.append("请参照《"+state["docs"][0]["title"]+"》核对适用要求。")
    prompt="请根据问题选一个核查提示。只输出选项编号。问题："+state["text"]+"\n"
    prompt+="\n".join(f"{i+1}. {line}" for i,line in enumerate(choices))
    if state["docs"]:prompt+="\n依据："+state["docs"][0]["text"][:240]
    try:
        output,usage=getattr(_context.get()[0],"generate",generate)(prompt)
    except (ImportError,RuntimeError,OSError,ValueError):
        return dict(source="rules",answer=template,steps=state["steps"]+["模型不可用，已退回规则查询"])
    valid=output.strip() in [str(i+1) for i in range(len(choices))]
    return dict(answer=choices[int(output.strip())-1] if valid else template,source="local",blocked=not valid,
                model="Qwen3-0.6B Q8_0",usage=usage,steps=state["steps"]+["校验模型选择与原始数据"])


def graph():
    builder=StateGraph(State)
    builder.add_node("supervisor",supervise)
    builder.add_edge(START,"supervisor")
    for name in NAMES:
        builder.add_node(name,worker(name))
        builder.add_edge(name,"reconcile")
    builder.add_conditional_edges("supervisor",lambda s:END if s.get("answer") else s["plan"])
    builder.add_node("reconcile",reconcile)
    builder.add_node("compose",compose)
    builder.add_node("investigator",assemble)
    builder.add_edge("reconcile","investigator")
    builder.add_edge("investigator","compose")
    builder.add_edge("compose",END)
    return builder.compile()


AGENT=graph()


def ask(question:Question,get,scopes):
    from agent_actions import candidate,propose
    if candidate(question.text):
        direct=propose(question,get)
        if direct:return direct
    from portfolio import interpret
    direct=interpret(question,get)
    if direct:return direct
    from plan_model import enabled
    if question.mode=='planner' and re.search('调查报告|制度|政策|手册|条款|查看原文|依据呢',question.text):
        question=question.model_copy(update={'mode':'local'})
    if enabled(question.mode,question.text):
        from planner import run
        return run(question,get)
    started=time.perf_counter()
    from dialogue import prepare,resolve
    text,ref,direct=prepare(question.text,question.ref,question.prior,question.topic,question.guide)
    if not direct:direct,ref=resolve(text,ref,question.prior,get,question.customer,question.page)
    if direct is not None:
        return {**direct,'ms':round(1000*(time.perf_counter()-started))}
    question=question.model_copy(update={'ref':ref,'text':text})
    token=_context.set((get,scopes))
    try:
        state=AGENT.invoke({**question.model_dump(),"ids":[],"facts":{},"docs":[],"source":"rules"},
                           {"recursion_limit":8})
    finally:
        _context.reset(token)
    state.pop("prior",None)
    state.pop("text",None)
    state.pop("parts",None)
    state["ms"]=round(1000*(time.perf_counter()-started))
    return state
