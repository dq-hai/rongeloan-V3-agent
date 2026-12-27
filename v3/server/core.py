"""Single-user lab backend. All amounts are simulated CNY."""
import json, os, sqlite3, time, calendar
from functools import lru_cache
from pathlib import Path
from datetime import date, timedelta, datetime
from contextlib import contextmanager

BASE=Path(__file__).resolve().parents[1]
ROOT=Path(os.getenv('DATA_DIR', BASE/'.runtime'))
ROOT.mkdir(exist_ok=True,parents=True)
DB=ROOT/'lab.sqlite'
STATES=['待初审','待补件','待复核','待签约','还款中','已结清','已驳回']
WORKSPACE=json.loads((BASE/'data/workspace.json').read_text(encoding='utf-8'))
PROFILES=json.loads((BASE/'data/profiles.json').read_text(encoding='utf8'))
ROLES=WORKSPACE['roles']
OPS=WORKSPACE['staff']
DOCS=['经营流水','用途凭证','经营资质']
def dump(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def now():return int(time.time()*1000)

@contextmanager
def connect(write=False):
    db=sqlite3.connect(DB,timeout=5)
    try:
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield db
        db.commit()
    finally:db.close()

def init():
    with connect(True) as db:
        db.execute('CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS config(id TEXT PRIMARY KEY,body TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at INTEGER, ref TEXT, actor TEXT, action TEXT, note TEXT, request TEXT UNIQUE)')
        db.execute('CREATE INDEX IF NOT EXISTS ref_idx ON events(ref,id)')
        db.execute("""CREATE TABLE IF NOT EXISTS agent_action(
            id TEXT PRIMARY KEY,owner TEXT NOT NULL,proposal TEXT,expires INTEGER NOT NULL,
            status TEXT NOT NULL,receipt TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS follow_schedule(
            event_id INTEGER PRIMARY KEY REFERENCES events(id),next_contact TEXT NOT NULL)""")
        db.execute('CREATE INDEX IF NOT EXISTS action_expiry ON agent_action(expires)')
        if db.execute('SELECT 1 FROM config').fetchone():return
        data=json.loads((BASE/'server/seed.json').read_text(encoding='utf-8'))
        t=now()
        cases=data.pop('cases')
        for c in reversed(cases):
            c['created']+=t
            if c.get('start'):c['start']+=t
            c['version']=1
            db.execute('INSERT INTO cases VALUES (?,?)',(c['id'],dump(c)))
        db.execute("INSERT INTO config VALUES ('lab',?)",(dump(data),))
        record(db,'系统','演示环境','初始化',f'导入 {len(cases)} 笔虚构申请',None)

def record(db,actor,ref,action,note,key):
    db.execute("INSERT INTO events(at,ref,actor,action,note,request) VALUES(?,?,?,?,?,?)",(now(),ref,actor,action,note,key))

def config(db):
    m=json.loads(db.execute('SELECT body FROM config').fetchone()[0])
    m.setdefault('settings',WORKSPACE['settings'].copy())
    for u in m['customers']:
        for k,v in PROFILES.get(str(u['id']),{}).items(): u.setdefault(k,v)
    for v in m['products']:
        if 'category' not in v and 0<v['id']<=len(WORKSPACE['productCategories']):
            v['category']=WORKSPACE['productCategories'][v['id']-1]
        for k,value in WORKSPACE['profileDefaults'].items(): v.setdefault(k,value)
    return m

def credit(u,threshold):
    scores=u.get('scores')
    if not scores: return None
    value=sum(scores)/len(scores)
    return 'C' if u.get('frozen') or value<threshold else 'B' if u.get('watch') or value<.6 else 'A'

def quote(c):
    n=c['term'];amt=c['amount'];v=c['product'];r=v['rate']/1200
    pm=amt*r/(1-(1+r)**-n) if r else amt/n
    left=amt;total=0;plan=[]
    start=datetime.fromtimestamp(c['start']/1000).date() if c.get('start') else date.today()
    for i in range(1,n+1):
        interest=round(left*r,2)
        principal=left if i==n else round(amt/n if v['method']=='等额本金' else pm-interest,2)
        if v['method']=='到期一次性还本付息':
            principal=amt if i==n else 0
            interest=round(amt*r*n,2) if i==n else 0
        left=round(left-principal,2)
        year,month=divmod(start.year*12+start.month-1+i,12)
        due=date(year,month+1,min(start.day,calendar.monthrange(year,month+1)[1]))
        plan.append(dict(period=i,due=str(due),principal=principal,interest=interest,total=round(principal+interest,2),left=left))
        total+=interest
    fee=round(amt*v['fee']/100,2)
    lo,hi=0,1
    for _ in range(48):
        mid=(lo+hi)/2
        if sum(p['total']/(1+mid)**p['period'] for p in plan)>amt-fee:lo=mid
        else:hi=mid
    return dict(plan=plan,fee=fee,interest=round(total,2),apr=round(((1+lo)**12-1)*100,2))

def flags(c,r):
    return [label for ok,label in [(c['burden']>=r['ratio'],'偿付比达到提示线'),(c['amount']>=r['limit']*10000,'大额申请'),(c['months']<r['months'],'经营时间较短')] if ok]

def enrich(c,people,today):
    a,n=c['amount'],c['term']; r=c['product']['rate']/1200
    interest=round(a*r,2)
    payment=a/n+interest if not r or c['product']['method']=='等额本金' else a*r/(1-(1+r)**-n)
    if c['product']['method']=='到期一次性还本付息':payment=a+a*r*n if n==1 else 0
    c.update(person=people[c['customer']],state=STATES[c['s']],burden=round((round(payment,2)+c['debt'])/c['income']*100,4),late=0,balance=0)
    c['flags']=flags(c,c['rule'])
    if c['s']==4:
        start=datetime.fromtimestamp(c['start']/1000).date()
        offset=n-1 if c['product']['method']=='到期一次性还本付息' else c['paid']
        y,m=divmod(start.year*12+start.month+offset,12)
        due=date(y,m+1,min(start.day,calendar.monthrange(y,m+1)[1]))
        bal=a
        for i in range(0 if c['product']['method']=='到期一次性还本付息' else c['paid']):
            bal=round(bal-round(a/n if c['product']['method']=='等额本金' else payment-round(bal*r,2),2),2)
        c.update(late=max(0,(today-due).days),balance=bal,due=str(due))
    return c

@lru_cache(maxsize=1)
def snapshot(path,revision,today):
    with connect() as db:
        meta=config(db);people={u['id']:u for u in meta['customers']}
        rows=[enrich(json.loads(b),people,today) for b, in db.execute('SELECT body FROM cases ORDER BY rowid DESC')]
        for u in meta['customers']:
            u['level']=credit(u,meta['settings']['riskWarningThreshold'])
            u.update(count=0,active=0,total=0)
        for c in rows:
            u=c['person']
            u['count']+=1
            u['active']+=int(c['s']==4)
            u['total']+=c['amount']
            if u.get('level')=='C':c['flags'].append('客户风险预警')
            elif u.get('watch'):c['flags'].append('重点观察')
            if c['product']['method']=='到期一次性还本付息':c['flags'].append('到期集中偿付，需核查末期金额')
    return meta,rows,{c['id']:c for c in rows}

def read():
    with connect() as db:revision=config(db)['revision']
    return snapshot(str(DB),revision,date.today())

def overview(rows):
    work=[c for c in rows if c['s']<4]
    late=[c for c in rows if c['late']]
    trend={str(date.today()-timedelta(days=i)):[0,0] for i in reversed(range(14))}
    for c in rows:
        k=str(datetime.fromtimestamp(c['created']/1000).date())
        if k in trend:
            trend[k][0]+=1;trend[k][1]+=int(3<=c['s']<=5)
    return dict(total=len(rows),open=len(work),amount=sum(c['amount'] for c in work),
                balance=round(sum(c['balance'] for c in rows),2),late=len(late),todo=sum(not c['follow'] for c in late),
                stages=[sum(c['s']==s for c in rows) for s in range(7)],trend=trend)

def replay(rows,old,new):
    before={c['id'] for c in rows if flags(c,old)}
    after={c['id'] for c in rows if flags(c,new)}
    return dict(before=len(before),after=len(after),add=sorted(after-before),remove=sorted(before-after))

