"""Read the demo snapshot and SQLite event log. Never proxy to a remote API."""
import json
from urllib.parse import urlsplit,parse_qsl
from datetime import date,timedelta
from .core import connect,quote,flags,ROLES


def events(ref):
    with connect() as db:
        return [dict(created_at=at,actor_id=user,action=action,note=note)
                for at,user,action,note in db.execute(
                    'SELECT at,actor,action,note FROM events WHERE ref=? ORDER BY id',(ref,))]


def approvals(ref):
    actions={'补件','补齐','提交复核','退回','复核通过','驳回','分派','流水核验','模拟签约放款'}
    return [r for r in events(ref) if r['action'] in actions]


def product(v):
    return dict(v,maxAmount=v['limit']*10000,methods=[v['method']],version=v['v'],active=v['on'])


def strategy(r):
    rules=[dict(code=key,field=field,op=op,threshold=r[key],enabled=True,reason=label)
           for key,field,op,label in [('ratio','首期偿付比（%）','GE','偿付比达到提示线'),
            ('limit','金额（万元）','GE','大额申请'),('months','经营月数','LT','经营时间较短')]]
    return dict(version=r['v'],rules=rules)


def snapshot_report(c):
    return dict(version=c['rule']['v'],points='模拟规则',hits=[dict(rule=dict(reason=s)) for s in c['flags']])


def statement(c):
    from read_tools import Unavailable
    if c['s'] not in (4,5):raise Unavailable('这笔模拟申请尚未放款，没有还款计划或交易明细。')
    plan=quote(c)['plan']
    paid=len(plan) if c['s']==5 else c['paid']
    schedule=[]
    ledger=[dict(kind='模拟放款',amount=c['amount'],created_at=c.get('start'))]
    for i,p in enumerate(plan):
        schedule.append(dict(period_no=p['period'],due_date=p['due'],principal=p['principal'],interest=p['interest'],
            paid_principal=p['principal'] if i<paid else 0,paid_interest=p['interest'] if i<paid else 0))
        if i<paid and p['total']:
            ledger.append(dict(kind=f"第 {p['period']} 期模拟还款",amount=p['total']))
    return dict(plan=schedule,ledger=ledger,funded=c['amount'],netPaid=round(sum(p['total'] for p in plan[:paid]),2),
                outstanding=round(sum(p['total'] for p in plan[paid:]),2),remainingPrincipal=c['balance'],
                balanced='未接入银行对账',notice='由模拟合同和已还期数推算，未记录的流水号与交易时间留空。')


def lookup(path,meta,rows,index,session):
    from read_tools import Unavailable
    url=urlsplit(path)
    params=dict(parse_qsl(url.query))
    path=url.path
    base,_,key=path.partition('/')
    page=int(params.get('page',1))
    offset=int(params.get('offset',0))
    size=int(params.get('size',10))
    term=params.get('q','')
    actor=(session or {}).get('actor')
    if path=='settings':return dict(meta['settings'],version=meta['revision'])
    if path=='desk':
        cid=int(params.get('customerId',0))
        cases=sorted((r for r in rows if not cid or r['customer']==cid),key=lambda r:(-r['created'],r['id']))
        return dict(cases=[dict(r,terms=r['product']) for r in cases[offset:offset+size]])
    if path=='customers':
        users=[u for u in meta['customers'] if term in u['name'] or term.upper()==u.get('code','').upper()]
        return dict(total=len(users),rows=users[(page-1)*20:page*20])
    if base=='customers' or path.startswith('risk/customers/'):
        uid=int(path.split('/')[-1])
        user=next((u for u in meta['customers'] if u['id']==uid),None)
        if not user:raise Unavailable('未找到对应的本地客户。')
        if base=='risk':
            return [dict(r,created_at=r['at'],actor_id=r['actor']) for r in user.get('records',[])]
        return dict(id=uid,version=meta["revision"],name=user['name'],code=user.get('code'),watch=user.get('watch',False),
                    frozen=user.get('frozen',False),materials=[],profile=user,
                    changes=[r for r in events(user.get('code','')) if r['action'] in ('新增客户','修改客户档案')])
    if base=='products':
        if not key:return [dict(id=v['id'],product=product(v)) for v in meta['products']]
        choices=meta['products']+[r['product'] for r in rows]
        item=next((v for v in choices if v['id']==int(key) and
                   ('version' not in params or v['v']==int(params['version']))),None)
        if item:return product(item)
        raise Unavailable('本地未保留该产品或指定版本。')
    if path=='risk/alerts':
        data=[dict(report=snapshot_report(r),caseId=r['id']) for r in rows if r['flags'] and r['s']<4]
        return data[(page-1)*20:page*20]
    if path.startswith('risk/cases/'):
        return [dict(report=snapshot_report(index[path.split('/')[-1]]))]
    if base=='risk':
        rule=meta['rule']
        if key=='active':return strategy(rule)
        versions={c['rule']['v']:c['rule'] for c in rows}
        for e in events('规则'):
            version=json.loads(e['note'])
            versions[version['v']]=version
        versions[rule['v']]=rule
        if key=='strategies':
            return [dict(strategy(r),status='生效' if r==rule else '留存快照')
                    for _,r in sorted(versions.items(),reverse=True)]
        if key.endswith('/replay'):
            candidate=versions.get(int(key.split('/')[1]))
            if not candidate:raise Unavailable('本地没有该版本的策略快照。')
            groups={k:[] for k in ('added','removed','kept','neither')}
            for c in rows:
                old=flags(c,rule)
                new=flags(c,candidate)
                group=('kept' if old else 'added') if new else ('removed' if old else 'neither')
                groups[group].append(c['id'])
            return dict(previous=rule['v'],candidate=candidate['v'],groups=groups)
    if path=='collections':
        end=str(date.today()+timedelta(days=7))
        upcoming=sorted((dict(r,next_contact=r.get('nextContact')) for r in rows
                         if r['s']==4 and (r['due']<=end or (r.get('nextContact') or '9999')<=str(date.today()))),
                        key=lambda r:r['due'])
        return upcoming[(page-1)*50:page*50]
    if base=='collections' and key:
        with connect() as db:
            records=[dict(created_at=t,actor_id=a,note=n,next_contact=d) for t,a,n,d in db.execute(
                """SELECT e.at,e.actor,e.note,f.next_contact FROM events e
                   LEFT JOIN follow_schedule f ON f.event_id=e.id
                   WHERE e.ref=? AND e.action='登记跟进' ORDER BY e.id""",(key,))]
        if not records and index[key].get('follow'):records=[dict(note=index[key]['follow'])]
        return records[::-1]
    if path in ('staff','staff/options','audit'):
        raise Unavailable('此查询需要正式服务的员工或审计权限。本地演示可查询当前员工和操作日志。')
    if not actor:raise Unavailable('请先登录当前演示会话。')
    if path=='identity/me':return dict(name=actor,role=ROLES[session['role']])
    with connect() as db:
        if base=='receipts':
            row=db.execute('SELECT ref FROM events WHERE actor=? AND request=?',(actor,key)).fetchone()
            if not row:raise Unavailable('当前演示账号没有这笔请求的回执。')
            return dict(id=row[0])
        if path=='identity/logs':
            return [dict(kind=action,time=at,result='已记录') for at,action in db.execute(
                'SELECT at,action FROM events WHERE actor=? ORDER BY id DESC LIMIT 50',(actor,))]
        if path=='desk/logs':
            where=' FROM events WHERE instr(ref||actor||action||coalesce(request,""),?)>0'
            args=[term]
            if params.get('requestId'):
                where+=' AND request=?'
                args.append(params['requestId'])
            total=db.execute('SELECT COUNT(*)'+where,args).fetchone()[0]
            logs=db.execute('SELECT at,actor,action,ref,request'+where+' ORDER BY id DESC LIMIT ? OFFSET ?',
                            (*args,size,(page-1)*size))
            return dict(total=total,rows=[dict(time=a,actor_id=b,action=c,target_id=d,request_id=e,result='已记录')
                                          for a,b,c,d,e in logs])
    raise Unavailable('当前演示库无此类记录。')
