"""Local confirmation store. Transactions are serialized by core.connect(True)."""
import json,uuid
from datetime import date,datetime,timedelta,timezone
from fastapi import HTTPException
from .core import config,dump,now,record

ROLES={'PRODUCT':3,'PROFILE':0,'FOLLOW':2,'ANNOUNCE':3}
FIELDS={'city':('城市',30),'occupation':('职业',40),'shop':('商户名称',64),
        'follow':('新增跟进 · 下次联系',500),'announcement':('公告',500),'active':('销售状态',3)}

def require(ok,code=409,message='数据已变更，请重新预览'):
    if not ok:raise HTTPException(code,message)

def changes(db,s,plan,commit=False):
    kind,items=plan['kind'],plan['items']
    require(ROLES.get(kind)==s['role'],403,'当前岗位无权执行此操作')
    require(1<=len(items)<=(20 if kind=='PRODUCT' else 1) and
            len({r['target'] for r in items})==len(items),422,'无效的操作范围')
    meta=config(db)
    cards=[]
    for r in items:
        target,version,field,value=(r[k] for k in ('target','version','field','value'))
        require(field in FIELDS and value.strip() and value.isprintable() and
                len(value)<=FIELDS[field][1],422,'字段内容无效或过长')
        after=value
        if kind=='PRODUCT':
            p=next((v for v in meta['products'] if str(v['id'])==target),None)
            require(p and p['v']==version and field=='active' and value in ('ON','OFF'))
            on=value=='ON'
            require(p['on']!=on and not (on and p.get('upcoming')))
            label=f"{p['name']} · 年利率 {p['rate']}%"
            before,after=('下架','在售') if on else ('在售','下架')
            p.update(on=on,v=version+1)
            audit=(target,'产品上下架',label+' → '+after)
        elif kind=='PROFILE':
            user=next((v for v in meta['customers'] if str(v['id'])==target),None)
            require(user and version==meta['revision'] and field in ('city','occupation','shop'))
            label=user['name']+' · '+user['code']
            before=user.get(field) or ''
            user[field]=value
            audit=(user['code'],'修改客户档案',FIELDS[field][0])
        elif kind=='ANNOUNCE':
            require(version==meta['revision'] and field=='announcement' and target=='workspace')
            label='工作台'
            before=meta['settings'].get(field) or ''
            meta['settings'][field]=value
            audit=(target,'更新公告','助手确认')
        else:
            row=db.execute('SELECT body FROM cases WHERE id=?',(target,)).fetchone()
            require(row and field=='follow')
            c=json.loads(row[0])
            require(c['version']==version and c['s']==4)
            day=date.fromisoformat(r['nextContact'])
            require(day>=datetime.now(timezone(timedelta(hours=8))).date(),422,'下次联系日期已过')
            label='贷后跟进'
            before='原定联系 '+(c.get('nextContact') or '未设置')
            after=value+' · '+str(day)
            c.update(follow=value,nextContact=str(day),version=version+1)
            if commit:db.execute('UPDATE cases SET body=? WHERE id=?',(dump(c),target))
            audit=(target,'登记跟进',value)
        require(before!=after,422,'新值与原值相同')
        cards.append(dict(target=target,version=version,label=label,field=FIELDS[field][0],
                          before=before,after=after))
        if commit:
            record(db,s['actor'],*audit,None)
            if kind=='FOLLOW':
                db.execute('INSERT INTO follow_schedule VALUES(last_insert_rowid(),?)',(r['nextContact'],))
    if commit:
        meta['revision']+=1
        db.execute("UPDATE config SET body=? WHERE id='lab'",(dump(meta),))
    return cards

def preview(db,s,out):
    plan=out.pop('proposal')
    cards=changes(db,s,plan)
    key=str(uuid.uuid4())
    owner=s.setdefault('actionOwner',uuid.uuid4().hex)
    expires=now()+300000
    db.execute("DELETE FROM agent_action WHERE expires<? AND status='PENDING'",(now(),))
    db.execute("INSERT INTO agent_action VALUES(?,?,?,?,'PENDING',NULL)",(key,owner,dump(plan),expires))
    out['action']=dict(id=key,kind=plan['kind'],expiresAt=expires,items=cards)

def decide(db,s,key,decision,rid):
    row=db.execute('SELECT proposal,expires,status,receipt FROM agent_action WHERE id=? AND owner=?',
                   (key,s.get('actionOwner'))).fetchone()
    require(row,404,'预览不存在或已过期')
    payload,expires,status,receipt=row
    execute=decision=='CONFIRM'
    final='EXECUTED' if execute else 'CANCELLED'
    if status!='PENDING':
        require(status==final,409,'本次操作已处理')
        return dict(json.loads(receipt),duplicate=True)
    require(not db.execute('SELECT 1 FROM events WHERE request=?',(rid,)).fetchone())
    require(expires>now(),409,'预览已过期，请重新发起')
    plan=json.loads(payload)
    count=len(changes(db,s,plan,True)) if execute else 0
    result=dict(id=key,status=final,count=count,requestId=rid)
    db.execute('UPDATE agent_action SET status=?,proposal=NULL,receipt=? WHERE id=?',(final,dump(result),key))
    record(db,s['actor'],key,'助手执行' if execute else '助手取消',
           plan['kind']+' '+','.join(r['target'] for r in plan['items']),rid)
    return result
