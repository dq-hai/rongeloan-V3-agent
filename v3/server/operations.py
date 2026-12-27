"""Local implementation of the first-generation admin contract, isolated from V3 cases."""
import hashlib, json, re, secrets, time
from datetime import datetime
from fastapi import APIRouter, Request, Depends, Header, HTTPException
from . import core

router = APIRouter(prefix="/identity")
tokens = {}

def external(name):
    return json.loads((core.BASE / "data" / (name + ".json")).read_text(encoding="utf-8-sig"))

def stamp():
    return datetime.now().isoformat(sep=" ", timespec="seconds")

def require(ok, msg="请检查填写内容", code=422):
    if not ok:
        raise HTTPException(code, msg)

def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def password_record(password):
    salt = secrets.token_hex(16)
    return {"salt": salt, "hash": digest(password, salt)}

def check_password(new):
    require(isinstance(new,str) and 8 <= len(new) <= 16 and all(re.search(s, new) for s in
        [r'\d', '[A-Z]', '[a-z]',r'[^A-Za-z0-9\s]']), "密码须为 8–16 位，包含大小写字母、数字和特殊符号")

def init():
    with core.connect(True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS ops (k TEXT PRIMARY KEY, body TEXT NOT NULL)")
        if not db.execute("SELECT 1 FROM ops WHERE k='accounts'").fetchone():
            demo = external('catalog')['demo']
            put(db, 'accounts', {demo['username']:dict(name='演示管理员',createdAt=stamp(),**password_record(demo['password']))})

def get(db,k):
    r=db.execute("SELECT body FROM ops WHERE k=?",(k,)).fetchone()
    if r: return json.loads(r[0])
    if k in ('users','applications','products'): return external(k)
    if k=='settings': return external('catalog')['settings']
    return []

def put(db,k,v):
    db.execute("INSERT OR REPLACE INTO ops VALUES (?,?)",(k,core.dump(v)))

def ok(data):
    return dict(code=200,data=data)

def auth(authorization:str=Header(default="")):
    token=authorization.removeprefix('Bearer ')
    user,until=tokens.get(token,('',0))
    require(until>time.time(),'请重新登录本地运营管理',401)
    return user

def expire(uid):
    for t,(u,_) in list(tokens.items()):
        if u==uid: tokens.pop(t,None)

def find(rows,key):
    item=next((r for r in rows if str(r['id'])==str(key)),None)
    require(item is not None,'找不到记录',404)
    return item

def audit(db,uid,kind,target,detail):
    logs=get(db,'logs')
    logs.insert(0,dict(time=stamp(),user=uid,kind=kind,target=str(target),detail=detail))
    put(db,'logs',logs)

@router.get("/catalog")
def catalog():
    return ok({**external("catalog"),"endpoints":external("endpoints")})

@router.post("/admin/login")
def login(body:dict):
    uid=body.get('username') or body.get('userName')
    with core.connect(True) as db:
        acc=get(db,'accounts').get(uid)
        require(acc and secrets.compare_digest(acc['hash'],digest(body.get('password',''),acc['salt'])),'账号或密码错误',401)
        audit(db,uid,'登录',uid,'本机浏览器')
        core.record(db,uid,'账号 '+uid,'登录','管理员登录',None)
    token=secrets.token_urlsafe(32)
    tokens[token]=(uid,time.time()+28800)
    return ok(dict(token=token,user=dict(userName=uid,name=acc['name'],idCard=acc.get('mask',''),createdAt=acc['createdAt'],role='管理员')))

@router.post("/logout")
def logout(authorization:str=Header(default='')):
    tokens.pop(authorization.removeprefix('Bearer '),None)
    return ok(True)

@router.post("/auth/register")
@router.post("/auth/reset-password")
def identity(body:dict, request:Request):
    register=request.url.path.endswith('/register')
    name=body.get("name","").strip()
    card=body.get("idCard","").upper()
    require(len(name)>=2 and re.fullmatch(r'\d{17}[\dX]',card) and
        "10X98765432"[sum(int(i)*w for i,w in zip(card,[7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]))%11]==card[-1],"姓名或身份证校验失败")
    pwd=body.get('password' if register else 'newPassword')
    check_password(pwd)
    fingerprint=hashlib.sha256(card.encode()).hexdigest()
    with core.connect(True) as db:
        accounts=get(db,'accounts')
        uid=next((u for u,a in accounts.items() if a.get('identity')==fingerprint),None)
        if register:
            require(not uid,'该身份已注册',409)
            while not uid or uid in accounts: uid=str(100000+secrets.randbelow(900000))
            accounts[uid]=dict(name=name,identity=fingerprint,mask=card[:3]+'***********'+card[-4:],createdAt=stamp())
        else:
            require(uid and accounts[uid]['name']==name,'身份信息不匹配',403)
        accounts[uid].update(password_record(pwd))
        put(db,'accounts',accounts)
    expire(uid)
    return ok({'username':uid,'userName':uid})

@router.post("/auth/change-password")
def change_password(body:dict,uid=Depends(auth)):
    check_password(body.get('newPassword'))
    with core.connect(True) as db:
        accounts=get(db,'accounts')
        a=accounts[uid]
        require(secrets.compare_digest(a['hash'],digest(body.get('oldPassword',''),a['salt'])),'当前密码错误',403)
        a.update(password_record(body['newPassword']))
        put(db,'accounts',accounts)
    expire(uid)
    return ok(True)

@router.get('/logs')
def history(uid=Depends(auth)):
    with core.connect() as db:
        return ok([a for a in get(db,'logs') if a['kind']!='登录' or a['user']==uid])

