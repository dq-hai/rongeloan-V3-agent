"""Start with an empty isolated database. Reopen the application and verify the recovered copy."""
import secrets,os,tempfile,json
from pathlib import Path
from urllib.request import Request
from backend_smoke import ROOT,check,http
from db_smoke import instance,migrate,MYSQL,Tools,LOCAL
import business_smoke

def readback(base):
    def post(path,data,token=''):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        req=Request(base+'/api/v3/'+path,None if data is None else json.dumps(data).encode(),headers)
        with http.open(req,timeout=8) as r:return json.load(r)
    token=post('identity/admin/login',{'username':'900001','password':os.environ['RONG_BOOTSTRAP_PASSWORD']})['token']
    assert post('desk/logs?q=case.create',None,token)['total']>=1
    assert post('identity/logout',{},token)['success']

if __name__=='__main__':
    with instance() as (port,sql,_,defaults), tempfile.TemporaryDirectory(dir=LOCAL) as files:
        name=migrate(port,sql,False)
        business_smoke.name=name
        business_smoke.sql=sql
        os.environ.update(RONG_FILES=files,RONG_BOOTSTRAP_USER='900001',RONG_BOOTSTRAP_PASSWORD=secrets.token_hex(24))
        check('prod',business_smoke.run)
        check('prod',readback)
        target=migrate(port,sql,False)
        origin=Tools(MYSQL,defaults,name)
        restored=Tools(MYSQL,defaults,target)
        f=LOCAL/Path(files).name/'recovery.sql'
        origin.backup(f)
        restored.restore(f)
        for table in ('loan_case','ledger_entry','staff','approval_event','stored_file','audit_log','installment'):
            assert origin.query(f'SELECT * FROM {table} ORDER BY 1,2')==restored.query(f'SELECT * FROM {table} ORDER BY 1,2')
        check('prod',readback)
        print('Empty DB, business flow, restart, backup, fresh DB restore, login/query/logout OK')
