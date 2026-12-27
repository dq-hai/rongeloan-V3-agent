from contextlib import asynccontextmanager
from typing import Literal
from functools import lru_cache
import secrets, threading
from fastapi import FastAPI, Response, Request, Header, Depends, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field,ConfigDict
from .core import *
from .agent import ask,engines,BOOK
from . import operations, agent_bridge, action_store
import uuid

sessions={}
@asynccontextmanager
async def lifespan(app):
    if os.getenv('APP_ENV','demo')!='demo':raise RuntimeError('模拟服务不能挂载为生产业务后端')
    init()
    operations.init()
    yield

app=FastAPI(title='融e贷 · 演示 API',version='3.0',lifespan=lifespan)
app.include_router(operations.router,prefix='/api/v3')
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
route='/api/v3'
@app.middleware('http')
async def guard(req:Request,call_next):
    if req.url.path.startswith(route):
        if req.method!='GET' and (req.headers.get('x-lab')!='1' or req.headers.get('sec-fetch-site')=='cross-site'):
            return JSONResponse({'detail':'请使用同源工作台'},403)
        if int(req.headers.get('content-length') or 0)>6*1024**2:return JSONResponse({'detail':'文件过大'},413)
    resp=await call_next(req)
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['X-Content-Type-Options']='nosniff'
    if req.url.path.startswith(route):resp.headers['Cache-Control']='no-store'
    return resp

class Obj(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)

def auth(req:Request):
    s=sessions.get(req.cookies.get('demo'))
    if not s or s['until']<time.time():raise HTTPException(401,'会话已过期，请刷新')
    if s.get('identity'):operations.auth(s['identity'])
    return s

@app.post(route+'/session')
def session(req:Request,res:Response,role:int=0):
    if role not in range(4):raise HTTPException(400)
    sessions.pop(req.cookies.get('demo'),None)
    sid=secrets.token_urlsafe(32)
    token=req.headers.get('Authorization','')
    user=operations.auth(token) if token else ''
    actor=f'{user} · {OPS[role]}' if user else OPS[role]
    sessions[sid]={'role':role,'actor':actor,'identity':token,'until':time.time()+28800}
    res.set_cookie('demo',sid,httponly=True,samesite='strict',max_age=28800)
    return {'actor':actor,'role':role,'mode':'demo','engines':engines()}

@app.post(route+'/signout')
def signout(req:Request,res:Response):
    sessions.pop(req.cookies.get('demo'),None)
    res.delete_cookie('demo')
    return {'ok':True}

@app.get(route+'/health')
def health():return dict(status='ok',mode='demo',engines=engines())

@app.get(route+'/workspace')
def workspace(s=Depends(auth)):
    m,rows,_=read()
    return {**m,'stats':overview(rows),'roles':ROLES,'staff':OPS,'states':STATES,'handbook':BOOK,'defaults':WORKSPACE}

@app.get(route+'/cases')
def cases(q:str='',stage:str='all',page:int=1,person:int=0,product:int=0,category:str='',s=Depends(auth)):
    m,a,_=read()
    filters={'all':lambda x:True,'open':lambda x:x['s']<4,'post':lambda x:x['s'] in [4,5],
             'late':lambda x:x['late']>0,'urgent':lambda x:x['late']>0 and not x['follow'],
             'flag':lambda x:x['flags'] and x['s']<4}
    ok=filters.get(stage,lambda x:str(x['s'])==stage)
    a=[c for c in a if ok(c) and (not person or c['customer']==person) and (not q or q.lower() in (c['id']+c['person']['name']+c['person']['shop']+c['owner']+c['product']['name']).lower())]
    if product:a=[c for c in a if c['product']['id']==product]
    if category:
        cats={v['id']:v['category'] for v in m['products']}
        a=[c for c in a if c['product'].get('category',cats.get(c['product']['id']))==category]
    size=m['settings']['defaultPageSize']
    start=max(0,page-1)*size
    return dict(total=len(a),rows=a[start:start+size])

@app.get(route+'/cases/{cid}')
def detail(cid:str,s=Depends(auth)):
    c=read()[2].get(cid)
    if not c:raise HTTPException(404)
    return {**c,'quote':quote(c),'logs':history(cid,1,s)['rows']}

@app.get(route+'/logs')
def history(q:str='',page:int=1,s=Depends(auth)):
    with connect() as db:
        size=config(db)['settings']['defaultPageSize']
        sql=" FROM events WHERE instr(ref||actor||action||note,?)>0"
        total=db.execute('SELECT COUNT(*)'+sql,(q,)).fetchone()[0]
        rows=db.execute('SELECT at,ref,actor,action,note'+sql+' ORDER BY id DESC LIMIT ? OFFSET ?',(q,size,max(0,page-1)*size)).fetchall()
    return dict(total=total,rows=rows)

class Rule(Obj):
    ratio:int=Field(ge=1,le=150)
    limit:int=Field(ge=1,le=500)
    months:int=Field(ge=0,le=120)

@app.post(route+'/replay')
def compare(r:Rule,s=Depends(auth)):
    m,a,_=read()
    return replay(a,m['rule'],r.model_dump())

class Product(Obj):
    id:int=0
    name:str=Field(min_length=1,max_length=24)
    rate:float=Field(ge=0,le=24)
    fee:float=Field(ge=0,le=5)
    limit:float=Field(ge=.1,le=500)
    method:Literal['等额本金','等额本息','到期一次性还本付息']
    category:str=Field(default='',max_length=32)
    minAmount:int=Field(default=1000,ge=1000)
    minTerm:int=Field(default=1,ge=1,le=60)
    maxTerm:int=Field(default=60,ge=1,le=60)
    minAge:int=Field(default=18,ge=18,le=100)
    maxAge:int=Field(default=70,ge=18,le=100)
    sellingPoints:str=Field(default='',max_length=600)
    description:str=Field(default='',max_length=2000)
    upcoming:bool=False
    on:bool=True

class Amount(Obj):
    amount:int=Field(ge=1000,le=5000000)
    term:int=Field(ge=1,le=60)

class Calc(Amount):
    product:Product

@app.post(route+'/quote')
def calc(x:Calc,s=Depends(auth)):return quote(x.model_dump())

class Apply(Amount):
    customer:int
    product:int
    income:int=Field(gt=0,le=10000000)
    debt:int=Field(ge=0,le=10000000)
    months:int=Field(ge=0,le=1200)
    purpose:str=Field(min_length=1,max_length=50)
    missing:list[str]=Field(max_length=3)
    consent:Literal[True]

class Event(Obj):
    action:str
    note:str=Field(default='',max_length=500)
    version:int
    confirm:bool=False
    approvedAmount:int|None=Field(default=None,ge=1000)
    loanTerm:int|None=Field(default=None,ge=1,le=60)
    rejectReason:str=Field(default='',max_length=120)
    supplementText:str=Field(default='',max_length=300)

def require(ok,msg='当前岗位没有权限',code=403):
    if not ok:raise HTTPException(code,msg)

def change(actor,key,callback):
    require(8<=len(key)<=90,'缺少业务流水号',400)
    with connect(True) as db:
        old=db.execute('SELECT ref,actor FROM events WHERE request=?',(key,)).fetchone()
        if old:
            require(actor==old[1])
            return {'id':old[0],'duplicate':True}
        meta=config(db)
        ref,label,note=callback(db,meta)
        record(db,actor,ref,label,note,key)
        meta['revision']+=1
        db.execute('UPDATE config SET body=?',(dump(meta),))
    return {'id':ref}

@app.post(route+'/cases')
def apply(x:Apply,s=Depends(auth),x_request_id:str=Header()):
    require(s['role']==0)
    def submit(db,m):
        v=next((v for v in m['products'] if v['id']==x.product and v['on']),None)
        require(v and not v['upcoming'] and v['minAmount']<=x.amount<=v['limit']*10000 and v['minTerm']<=x.term<=v['maxTerm'],'产品不可用或金额、期限超出范围',422)
        customer=next((u for u in m['customers'] if u['id']==x.customer),None)
        require(customer and not customer.get('frozen'),'客户不存在或额度已冻结',422)
        if customer.get('birth'):
            born=date.fromisoformat(customer['birth']);d=date.today()
            age=d.year-born.year-((d.month,d.day)<(born.month,born.day))
            require(v['minAge']<=age<=v['maxAge'],'年龄不满足产品准入要求',422)
        require(any(p['id']==x.customer for p in m['customers']) and set(x.missing)<=set(DOCS),'材料或客户无效',422)
        cid='RE'+str(260001+db.execute('SELECT COUNT(*) FROM cases').fetchone()[0])
        c={**x.model_dump(),'id':cid,'product':v,'rule':m['rule'],'version':1,'created':now(),'owner':s['actor'],'s':0,'paid':0,'follow':'','note':''}
        db.execute('INSERT INTO cases VALUES (?,?)',(cid,dump(c)))
        return cid,'申请受理',x.purpose
    return change(s['actor'],x_request_id,submit)

TRANSITIONS={'补件':(0,[0],1),'补齐':(0,[1],0),'提交复核':(0,[0],2),'退回':(1,[2],0),'复核通过':(1,[2],3),'驳回':(1,[2],6),'模拟签约放款':(1,[3],4),'登记跟进':(2,[4],4),'整期还款':(2,[4],4),'分派':(1,[0,1,2,3],None),'流水核验':(0,[0],0)}
@app.post(route+'/cases/{cid}/events')
def transition(cid:str,x:Event,s=Depends(auth),x_request_id:str=Header()):
    a=x.action
    require(a in TRANSITIONS,'动作无效',400)
    role,valid,to=TRANSITIONS[a];require(s['role']==role)
    def commit(db,m):
        row=db.execute('SELECT body FROM cases WHERE id=?',(cid,)).fetchone()
        require(row,'找不到申请',404);c=json.loads(row[0])
        require(c['version']==x.version and c['s'] in valid,'申请已变化，请刷新后重试',409)
        note=x.note
        if c['s']<4:
            require(m['settings']['approvalEnabled'],'审批流程已关闭')
        if a in ['提交复核','复核通过','模拟签约放款']:
            customer=next(u for u in m['customers'] if u['id']==c['customer'])
            require(not customer.get('frozen'),'客户额度已冻结',409)
        if a=='复核通过':
            amt=x.approvedAmount or c['amount'];term=x.loanTerm or c['term']
            product=c['product']
            require(product.get('minAmount',1000)<=amt<=c['amount'] and product.get('minTerm',1)<=term<=product.get('maxTerm',60),'核准金额或期限超限',422)
            require(x.note,'请填写核查意见',422)
            c.update(requestedAmount=c['amount'],requestedTerm=c['term'],amount=amt,term=term)
            note+=f' · 核准 {amt} 元 / {term} 期'
        if a=='驳回':
            require(x.rejectReason in operations.external('catalog')['reasons'],'请选择驳回原因',422)
            c['rejectReason']=x.rejectReason
            note=x.rejectReason+' · '+note
        if a=='补件' and x.supplementText:
            c['missing']=list(dict.fromkeys(c['missing']+[x.supplementText]))
            note+=' · 补件要求 '+x.supplementText
        if a in ['模拟签约放款','整期还款','补齐']:require(x.confirm,'需人工确认',422)
        else:require(note,'请填写意见',422)
        if a in ['提交复核','复核通过']:require(not c['missing'] and x.confirm,'请补齐材料并确认核查',422)
        if a=='补件' and not c['missing']:c['missing']=['补充说明']
        if a=='补齐':c['missing']=[];c.pop('evidence',None)
        if a=='流水核验':c['evidence']=note
        elif a=='分派':
            require(note in WORKSPACE['owners'],'经办人无效',422);c['owner']=note
        elif a=='模拟签约放款':
            c['start']=now();c['confirmed']=True
            note=f"模拟确认年化 {quote(c)['apr']}%"
        elif a=='登记跟进':c['follow']=note
        elif a=='整期还款':
            if c['product']['method']=='到期一次性还本付息':c['paid']=c['term']-1
            pay=quote(c)['plan'][c['paid']]
            note=f"第 {c['paid']+1} 期，模拟入账 {pay['total']} 元"
            c['paid']+=1;c['follow']=''
        else:c['note']=note
        if to is not None:c['s']=5 if c['paid']==c['term'] else to
        c['version']+=1
        db.execute('UPDATE cases SET body=? WHERE id=?',(dump(c),cid))
        return cid,a,note
    return change(s['actor'],x_request_id,commit)

@app.post(route+'/config')
def configure(x:Product|Rule,revision:int,s=Depends(auth),x_request_id:str=Header()):
    require(s['role']==3)
    def update(db,m):
        require(revision==m['revision'],'数据已更新，请刷新',409)
        if isinstance(x,Rule):
            m['rule']={**x.model_dump(),'v':m['rule']['v']+1}
            return '规则','发布 v'+str(m['rule']['v']),dump(m['rule'])
        require(x.minAmount<=x.limit*10000 and x.minTerm<=x.maxTerm and x.minAge<=x.maxAge and not (x.on and x.upcoming),'请检查金额、期数、年龄及销售状态',422)
        rows=m['products']
        old=next((v for v in rows if v['id']==x.id),None)
        require(not x.id or old,'产品不存在',404)
        require(not any(v['name']==x.name and v['id']!=x.id for v in rows),'产品重名',409)
        v={**x.model_dump(),'id':x.id or max([m.get('lastProduct',0)]+[v['id'] for v in rows])+1,'v':old['v']+1 if old else 1}
        if old:old.update(v)
        else:rows.append(v);m['lastProduct']=v['id']
        return x.name,'产品 v'+str(v['v']),dump(v)
    return change(s['actor'],x_request_id,update)


class Preferences(Obj):
    approvalEnabled:bool
    defaultPageSize:Literal[5,10,20,50]
    riskWarningThreshold:float=Field(ge=0,le=1)
    announcement:str=Field(default='',max_length=500)

class Customer(Obj):
    name:str=Field(min_length=1,max_length=40)
    shop:str=Field(min_length=1,max_length=80)
    city:str=Field(min_length=1,max_length=30)
    occupation:str=Field(min_length=1,max_length=40)
    scores:list[float]=Field(min_length=3,max_length=3)
    birth:date
    employed:date

class Risk(Obj):
    customer:int
    action:str
    note:str=Field(min_length=1,max_length=300)

class Remove(Obj):
    remove:int

@app.post(route+'/manage')
def manage(x:Preferences|Customer|Risk|Remove,revision:int,s=Depends(auth),x_request_id:str=Header()):
    def update(db,m):
        require(revision==m['revision'],'数据已更新，请刷新',409)
        if isinstance(x,Preferences):
            require(s['role']==3)
            m['settings']=x.model_dump()
            return '系统设置','保存设置',dump(m['settings'])
        if isinstance(x,Customer):
            require(s['role']==0)
            require(all(0<=v<=1 for v in x.scores) and x.birth<x.employed<=date.today(),'请检查评分和出生、从业日期',422)
            cid=max([0]+[u['id'] for u in m['customers']])+1
            code=f'KH{cid:05d}'
            m['customers'].append(dict(id=cid,code=code,**x.model_dump(mode='json')))
            return code,'新增客户',x.name
        if isinstance(x,Risk):
            require(s['role'] in (1,2))
            actions=operations.external('catalog')['actions']
            require(x.action in actions+['解除冻结','解除观察'],'风控动作无效',422)
            u=next((u for u in m['customers'] if u['id']==x.customer),None)
            require(u,'客户不存在',404)
            if x.action in ('冻结账号/额度','解除冻结'):u['frozen']=x.action=='冻结账号/额度'
            if x.action in ('标记重点观察','解除观察'):u['watch']=x.action=='标记重点观察'
            u['riskAction']=x.action
            u.setdefault('records',[]).insert(0,dict(at=now(),actor=s['actor'],action=x.action,note=x.note))
            return u['code'],x.action,x.note
        require(s['role']==3)
        item=next((v for v in m['products'] if v['id']==x.remove),None)
        require(item and len(m['products'])>1,'请保留至少一个产品',422)
        require(not any(json.loads(body)['product']['id']==x.remove for body, in db.execute('SELECT body FROM cases')),'已有申请关联，请下架产品',409)
        m['products'].remove(item)
        return item['name'],'删除产品','无关联申请'
    return change(s['actor'],x_request_id,update)

@app.get(route+'/analysis')
def analysis(product:int=0,s=Depends(auth)):
    _,rows,_=read()
    return {'rows':[dict(id=c['id'],customer=c['customer'],product=c['product']['id'],amount=c['amount'],
        requested=c.get('requestedAmount',c['amount']),created=c['created'],start=c.get('start'),
        s=c['s'],balance=c['balance'],late=c['late']) for c in rows if not product or c['product']['id']==product]}

class Question(Obj):
    text:str=Field(min_length=1,max_length=350)
    mode:Literal['local','cloud','rules','planner']
    ref:str=''
    prior:list[str]=Field(default=[],max_length=5)
    topic:str=Field(default='',max_length=24)
    guide:str=Field(default='',max_length=32)
    customer:int=Field(default=0,ge=0,le=9007199254740991)
    page:int=Field(default=1,ge=1,le=99999)

@app.post(route+'/ask')
def chat(x:Question,s=Depends(auth)):
    try:
        from plan_model import enabled
        from agent_actions import candidate
        if candidate(x.text) or agent_bridge.EXTENDED.search(x.text) or enabled(x.mode,x.text):
            out=agent_bridge.investigate(x,s)
        else:out=ask(x.text,x.mode,x.ref,x.prior,x.topic,x.guide,x.customer,x.page,s)
    except ValueError as e:raise HTTPException(422,str(e))
    except Exception:raise HTTPException(503,'推理失败，请检查服务配置。未切换为模拟结果。')
    with connect(True) as db:
        if out.get('proposal'):action_store.preview(db,s,out)
        if out.get('report'):
            rid=str(uuid.uuid4())
            pending=s.setdefault('reports',{})
            pending[rid]=(out['ref'],out['facts']['申请版本'])
            if len(pending)>20:pending.pop(next(iter(pending)))
            out['reportId']=rid
        record(db,s['actor'],out.get('ref') or '助手','操作预览' if out.get('action') else '只读查询',
               out['source']+' / '+out.get('tool','拦截')+' / '+' → '.join(out.get('steps',[])),None)
    return out

class ActionDecision(Obj):
    id:uuid.UUID
    decision:Literal['CONFIRM','CANCEL']

@app.post(route+'/agent/actions')
def decide_action(x:ActionDecision,s=Depends(auth),x_request_id:str=Header(min_length=1,max_length=128)):
    with connect(True) as db:
        return action_store.decide(db,s,str(x.id),x.decision,x_request_id)

class ReportCheck(Obj):
    id:uuid.UUID
    decision:Literal['CHECKED','RETURNED']

@app.post(route+'/agent/check')
def check_report(x:ReportCheck,s=Depends(auth)):
    rid=str(x.id)
    with connect(True) as db:
        pending=s.get('reports',{})
        require(rid in pending,'报告已处理或不属于当前会话',409)
        ref,version=pending[rid]
        row=db.execute('SELECT body FROM cases WHERE id=?',(ref,)).fetchone()
        require(row and json.loads(row[0])['version']==version,'申请有变更，请重新调查',409)
        record(db,s['actor'],ref,'报告复核',x.decision+' / '+rid,None)
        del pending[rid]
    return dict(id=rid,decision=x.decision)

@lru_cache(maxsize=1)
def ocr_engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)

ocrlock=threading.Lock()
@app.post(route+'/ocr')
def ocr(file:bytes=File(),s=Depends(auth)):
    from PIL import Image
    import io,numpy
    require(len(file)<=5*1024*1024,'文件超过 5 MB',413)
    try:
        im=Image.open(io.BytesIO(file))
        require(im.format in ['PNG','JPEG'] and im.width*im.height<=10000000,'仅限 1000 万像素以内 PNG 或 JPEG',422)
        with ocrlock:lines,_=ocr_engine()(numpy.asarray(im.convert('RGB')))
    except (OSError,ValueError,Image.DecompressionBombError):raise HTTPException(422,'请检查图片格式')
    return [{'text':t,'confidence':round(float(score),4)} for _,t,score in lines or []]

if (BASE/'dist').exists():app.mount('/',StaticFiles(directory=BASE/'dist',html=True),name='ui')

