from backend_smoke import ROOT,check,http
from db_smoke import instance,migrate
import business_smoke
import json,os,secrets,socket,subprocess,tempfile,time

def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

def exercise(base):
    env={**os.environ,"RONG_API_URL":base+"/api/v3","PYTHONUTF8":"1",
         "PYTHONPATH":os.pathsep.join(str(ROOT/p) for p in (".local/ai-packages","ai-service"))}
    for k in list(env):
        if k.startswith("RONG_DB") or k in ("RONG_JWT_SECRET","RONG_BOOTSTRAP_PASSWORD"):env.pop(k)
    proc=subprocess.Popen([ROOT/"v3/.venv/Scripts/python.exe","-m","uvicorn","main:app","--app-dir","ai-service",
        "--host","127.0.0.1","--port",str(ai_port),"--no-access-log"],env=env)
    try:
        for _ in range(120):
            try:
                if http.open(os.environ["RONG_AI_URL"]+"/health",timeout=2).status==200:break
            except OSError:time.sleep(.25)
        else:raise TimeoutError("ai not ready")
        business_smoke.run(base)
    finally:
        proc.terminate()
        proc.wait(timeout=12)

if __name__=="__main__":
    ai_port=port()
    with instance() as (db_port,sql,_,_), tempfile.TemporaryDirectory() as files:
        business_smoke.name=migrate(db_port,sql,False)
        business_smoke.sql=sql
        os.environ.update(RONG_FILES=files,RONG_BOOTSTRAP_USER="900001",RONG_BOOTSTRAP_PASSWORD=secrets.token_hex(20),
            RONG_AI_KEY=secrets.token_hex(32),RONG_AI_URL=f"http://127.0.0.1:{ai_port}",RONG_TEST_AI="1")
        check("prod",exercise)
