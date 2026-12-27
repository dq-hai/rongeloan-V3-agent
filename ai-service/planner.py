"""Request-scoped LangGraph loop for Qwen-planned read-only investigations."""
from contextvars import ContextVar
from typing import TypedDict
import time,re
import httpx
from fastapi import HTTPException
from langgraph.graph import StateGraph,START,END
from dialogue import STATES,WRITE,prepare,result
from plan_model import local,select
from plan_builder import build,extract,label
from plan_tools import execute
from planner_catalog import TOOLS,Reader,StopPlan
from read_tools import Unavailable

class Job:
    def __init__(self,question,get,text,ref):
        self.question=question
        self.start=time.monotonic()
        self.reader=Reader(get,self.start+48)
        self.text=text
        self.args=extract(text,ref,question.customer)
        self.case_customers={}
        self.success={}
        self.explore=False
        self.deps={}
        self.pending=[]
        self.done=[]
        self.failed=[]
        self.notes=[]
        self.sections=[]
        self.decisions=[]
        self.fallback=False
        self.rounds=0
        self.tokens=0
        self.next=''

    def choose(self,choices,observation=''):
        if self.fallback or self.rounds>=4 or time.monotonic()>self.reader.deadline:return []
        self.rounds+=1
        try:
            ids,usage=select(getattr(self.reader.get,'planner',local),choices,self.text,observation)
            self.tokens+=usage.get('completion_tokens',0)
            self.decisions.append(dict(phase='调整' if observation else '规划',tools=list(map(label,ids)),
                observation=observation,ms=round(1000*(time.monotonic()-self.start))))
            return ids
        except (ValueError,ImportError,RuntimeError,OSError,TimeoutError,AssertionError,KeyError,TypeError,IndexError):
            self.fallback=True
            self.notes.append('模型不可用或规划无效，仅执行明确查询和必要依赖')
            return []

    def add(self,key,out,ref):
        if not out:raise Unavailable('该工具没有可展示的查询结果')
        if out.get('tool')=='clarify':raise Unavailable(out['answer'])
        item={field:out[field] for field in ('facts','columns','rows','page','more','choices','trend','title') if field in out}
        item.update(tool=key,ref=ref or '',source=TOOLS[key].path)
        if item.get('more'):self.notes.append(label(key)+'仅展示本页，可在业务数据查询中继续翻页')
        self.sections.append(item)

    def step(self):
        k=self.next
        self.pending.remove(k)
        a=self.args
        refs=a['refs']
        scoped=TOOLS[k].requires=='case' or k in ('person','actions') and not a['customer'] or (
            k in ('product','history') and 'case' in self.deps[k])
        targets=refs if scoped else ['']
        if not targets:raise StopPlan('没有明确的申请编号，请先选择申请。')
        ok=False
        for ref in targets:
            if time.monotonic()>self.reader.deadline:raise StopPlan('达到执行时限')
            try:
                if ref and any(ref not in self.success.get(s,set()) for s in self.deps[k]
                               if s in ('case','person') and '' not in self.success.get(s,set())):
                    raise Unavailable('该申请的上游核查未完成，跳过关联查询')
                if k=='money' and self.reader.cache.get('cases/'+ref,{}).get('state') in (
                       'INITIAL','SUPPLEMENT','REVIEW','CONTRACT','FUNDING','DRAFT','REJECTED','WITHDRAWN',
                       '待初审','待补件','待复核','待签约','已驳回','已撤销','待放款','草稿'):
                    raise Unavailable('尚未放款，跳过账本查询')
                for out in execute(self,k,ref):self.add(k,out,ref)
                self.success.setdefault(k,set()).add(ref)
                ok=True
            except Unavailable as exc:
                self.notes.append(f"{ref} {label(k)} · {exc}".strip())
            except HTTPException as exc:
                if exc.status_code in (401,403):raise
                self.notes.append(f'{label(k)}查询失败（HTTP {exc.status_code}）')
            except (TimeoutError,OSError,httpx.TransportError):
                self.notes.append(label(k)+'读取超时或不可用')
            except (KeyError,ValueError,TypeError,IndexError):
                self.notes.append(label(k)+'参数或返回字段无效，停止该分支')
        (self.done if ok else self.failed).append(k)

    def refine(self):
        # A broad investigation may add a new, relevant tool after seeing the case.
        if not self.explore or 'case' not in self.done or self.fallback:return
        self.explore=False
        docs=[self.reader.cache['cases/'+ref] for ref in self.success.get('case',set())]
        missing=sum(bool(d.get('details',{}).get('missing')) for d in docs)
        funded=sum(d.get('state') in ('ACTIVE','SETTLED','还款中','已结清') for d in docs)
        options=['person','files']+(['money'] if funded else [])
        available=[k for k in options if k not in self.deps]
        if not available or len(self.deps)>7:return
        info=f'已核查{len(docs)}笔，{missing}笔登记缺件，{funded}笔已放款。请选择一项补充调查。'
        pick=self.choose(available,info)
        if not pick:return
        k=pick[0]
        if k=='files' and 'person' not in self.deps:
            self.deps['person']=['case']
            self.pending.append('person')
        self.deps[k]=['case','person'] if k=='files' else ['case']
        self.pending.append(k)
        self.notes.append('根据申请结果追加：'+label(k))

    def adjust(self):
        self.refine()
        # Suppress downstream work if its authoritative source is missing.
        for k in self.pending.copy():
            if set(self.deps[k])&set(self.failed):
                self.pending.remove(k)
                self.failed.append(k)
                self.notes.append(label(k)+'缺少上游结果，已跳过')
        ready=[k for k in self.pending if set(self.deps[k])<=set(self.done)]
        if not ready:
            self.next=''
            return
        self.next=ready[0]
        if not self.done and not self.failed:return
        states=sorted({str(doc.get('state')) for p,doc in self.reader.cache.items()
                       if p.startswith('cases/') and isinstance(doc,dict)})
        seen='、'.join(map(label,self.done))
        info=f'已完成{seen}，关联{len(self.args["refs"])}笔申请。'
        if states:info+='申请状态：'+'、'.join(STATES.get(s,s) for s in states if s in STATES or s in STATES.values())
        if self.failed:info+='不可用：'+'、'.join(map(label,self.failed))
        if len(ready)>1:
            chosen=self.choose(ready,info)
            if chosen:self.next=chosen[0]

    def finish(self):
        names=lambda keys:[label(k) for k in keys]
        calls=self.reader.calls
        scoped=[r for r in self.args['refs'] if any(r in values for values in self.success.values()) or
                any(p['tool'] in ('recent','history','due','alerts') and any(row[0]==r for row in p.get('rows',[])) for p in self.sections)]
        ids=scoped or next(([r[0] for r in part.get('rows',[])[:5]] for part in self.sections
                                      if part.get('columns',[''])[0]=='申请编号'),[])
        ref=ids[0] if len(ids)==1 else ''
        notes=list(dict.fromkeys(self.notes))
        parts=self.sections
        answer=f'已完成 {len(self.done)} 项查询，整理出 {len(parts)} 组记录。' if parts else '没有足够的可用数据，请查看下方说明。'
        if self.failed and parts:answer+='部分步骤未完成。'
        for ident in ids[:5]:
            info={k:v for p in parts if p['ref']==ident and p['tool'] in ('case','person') for k,v in p['facts'].items()}
            if '状态' not in info:continue
            who=info.get('申请人','')
            answer+=f"\n{ident} {who} · {info['状态']}，申请 {info['申请金额（元）']} 元，{info['申请期数']} 期。"
        sums=[(p['ref'],p['facts'].get('剩余本金（元）')) for p in parts if p['tool']=='money']
        for ident,value in dict(sums).items():
            if value and value!='—':answer+=f'\n{ident} 剩余本金 {value} 元。'
        if self.metrics and parts:
            from portfolio import render
            answer=render({k:v for part in parts for k,v in part['facts'].items()})
            if self.failed:answer+='部分统计不可用。'
        steps=['规划：'+'、'.join(names(self.deps))]+[c['name']+' '+c['status']+' '+str(c['ms'])+' ms' for c in calls]
        out=result(answer,'planner',ref,ids[:5],steps=steps)
        out.update(source='local' if self.decisions else 'rules',sections=parts,warnings=notes,
            orchestration=dict(decisions=self.decisions,plan=[dict(name=label(k),requires=names(v)) for k,v in self.deps.items()],
                calls=calls,completed=names(self.done),skipped=names(self.failed),fallback=self.fallback,tokens=self.tokens),
            ms=round(1000*(time.monotonic()-self.start)))
        if self.decisions:out.update(model='Qwen3-0.6B Q8_0',usage={'completion_tokens':self.tokens})
        if self.args['customer'] and not ref and set(self.done)&{'people','person','history','actions'}:out['customer']=self.args['customer']
        return out

class State(TypedDict,total=False):
    more:bool
    count:int

_current:ContextVar[Job]=ContextVar('planned_query')

def plan(state):
    job=_current.get()
    build(job)
    return {'count':0}

def act(state):
    _current.get().step()
    return {'count':state['count']+1}

def observe(state):
    job=_current.get()
    job.adjust()
    return {'more':bool(job.next)}

def graph():
    g=StateGraph(State)
    g.add_node('plan',plan)
    g.add_node('execute',act)
    g.add_node('observe',observe)
    g.add_edge(START,'plan')
    g.add_edge('plan','observe')
    g.add_conditional_edges('observe',lambda s:'execute' if s['more'] else END)
    g.add_edge('execute','observe')
    return g.compile()

GRAPH=graph()

def run(question,get,metrics=None,hints=None):
    if WRITE.search(question.text) or re.search('代办放款|执行放款|帮我审批|重置密码|更新资料|发送通知|执行催收|写入|批量通过',question.text):
        return {**result('规划器只允许查询，请在工作台人工办理。','guard',steps=['拒绝写入']),'source':'guard'}
    text,ref,early=prepare(question.text,question.ref,question.prior,question.topic,question.guide)
    if early:return early
    if re.search('去年|上个月|过去一年|最近.{1,3}个月|过去.{1,3}个月|近一年|上季度',text):
        return result('暂不支持这个日期区间，请指定申请编号或查询当前报表。','clarify')
    try:job=Job(question,get,text,ref)
    except StopPlan as exc:return result(str(exc),'clarify')
    job.metrics=metrics or []
    job.hints=hints or []
    if job.metrics:
        job.args.update(refs=[],key=None,customer=0,latest=False)
    token=_current.set(job)
    try:
        GRAPH.invoke({'count':0},{'recursion_limit':25})
    except StopPlan as exc:job.notes.append(str(exc))
    finally:_current.reset(token)
    return job.finish()
