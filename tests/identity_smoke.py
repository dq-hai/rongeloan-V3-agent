"""Exercise auth APIs on a standalone local MySQL data directory."""
import json
import os
import secrets
from urllib.error import HTTPError
from urllib.request import Request
from backend_smoke import check,http
from db_smoke import instance,migrate

def exercise(base):
    def api(path,body=None,token=None,expected=200,method=None):
        headers={"Content-Type":"application/json"}
        if token:
            headers["Authorization"]="Bearer "+token
        req=Request(base+"/api/v3/"+path,json.dumps(body).encode() if body is not None else None,
                    headers,method=method)
        try:
            res=http.open(req,timeout=10)
        except HTTPError as ex:
            res=ex
        with res:
            raw=res.read()
            assert res.status==expected,(path,expected,res.status,raw[:140] if res.status>=400 else '')
            return json.loads(raw or b'{}')
    def login(name,pw,status=200):
        return api("identity/admin/login",{"username":name,"password":pw},expected=status)
    admin=login(os.environ["RONG_BOOTSTRAP_USER"],os.environ["RONG_BOOTSTRAP_PASSWORD"])["token"]
    pw=secrets.token_hex(16)
    registered=api("identity/auth/register",{"name":"测试员工","password":pw})
    assert registered["status"]=="PENDING"
    uname=registered["username"]
    login(uname,pw,401)
    api("staff",expected=401)
    rows=api("staff",token=admin)
    user=next(a for a in rows if a['username']==uname)
    assert 'password_hash' not in str(rows)
    path=f"staff/{user['id']}"
    def assign(status,role="INITIAL"):
        api(path,{"departmentId":1,"status":status,"role":role},admin,method="PUT")
    assign("ACTIVE")
    data=login(uname,pw)
    old=data["token"]
    assert api("identity/me",token=old)["id"]==user["id"]
    api("staff",token=old,expected=403)
    api("audit",token=old,expected=403)
    assert api("audit",token=admin)
    api("staff/departments",{"name":"独立测试部门"},admin)
    sql(f"""INSERT INTO {name}.customer(code,name,owner_id,department_id) VALUES
        ('D1','同部门',1,1),('D2','不同部门',1,2)""")
    assert api("customers/1",token=old)["code"]=="D1"
    api("customers/2",token=old,expected=403)
    print("Department and audit scopes OK",flush=True)
    api(path,{"departmentId":1,"status":"ACTIVE","role":"ADMIN"},old,403,"PUT")
    refresh={"refreshToken":data["refreshToken"]}
    t=api("identity/refresh",refresh)["token"]
    api("identity/refresh",refresh,expected=401)
    api("identity/me",token=old,expected=401)
    api("identity/logout",{},t)
    api("identity/me",token=t,expected=401)
    print("Rotated refresh, session revocation and role restrictions OK",flush=True)
    t=login(uname,pw)["token"]
    new=secrets.token_hex(16)
    api("identity/auth/change-password",{"oldPassword":pw,"newPassword":new},t)
    api("identity/me",token=t,expected=401)
    login(uname,pw,401)
    t=login(uname,new)["token"]
    code=api(path+"/reset-token",{},admin)["token"]
    reset={"token":code,"newPassword":pw}
    api("identity/auth/reset-password",reset)
    api("identity/auth/reset-password",reset,expected=401)
    api("identity/me",token=t,expected=401)
    t=login(uname,pw)["token"]
    assign("FROZEN")
    api("identity/me",token=t,expected=401)
    login(uname,pw,401)
    assign("ACTIVE")
    t=login(uname,pw)["token"]
    assert len(api("identity/logs",token=t))>=5
    print("Registration, activation, password change, one-time reset and freeze OK",flush=True)
    for _ in range(5):
        login(uname,"NO_LOG_BAD_PASSWORD",401)
    login(uname,pw,401)
    print("Account lock after five failures OK",flush=True)
    for _ in range(42):
        try:
            api("identity/admin/login",{},expected=400)
        except AssertionError as exc:
            if exc.args[0][2] != 429: raise
            print("IP limit reached",flush=True)
            break
    else:
        raise AssertionError("Rate limiter not reached")


if __name__=="__main__":
    with instance() as (port,sql,run,defaults):
        name=migrate(port,sql)
        os.environ.update(RONG_BOOTSTRAP_USER="900001",RONG_BOOTSTRAP_PASSWORD=secrets.token_hex(24))
        check("prod",exercise)
        assert int(sql(f"SELECT COUNT(*) FROM {name}.audit_log WHERE result='DENIED'"))>=5
        print("Audit persisted OK")
