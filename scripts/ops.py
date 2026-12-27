"""Operations for the offline UI, Java/AI processes and the loopback Compose stack."""
from contextlib import ExitStack
import argparse,os,sys,secrets,subprocess,shutil,socket,time,json,urllib.request,signal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
V3=ROOT/'v3'
LOCAL=ROOT/'.local'
ENV=LOCAL/'deploy'/'.env'
WIN=os.name=='nt'
PY=V3/('.venv/Scripts/python.exe' if WIN else '.venv/bin/python')
NPM='npm.cmd' if WIN else 'npm'
HIDDEN=subprocess.CREATE_NO_WINDOW if WIN else 0
ARGS=argparse.ArgumentParser(description=__doc__)
ARGS.add_argument('command',choices=['check','init','install','build','start','serve','stop','status','test','knowledge','compose','backup','restore'])
ARGS.add_argument('args',nargs='*')
ARGS.add_argument('--offline',action='store_true')
ARGS.add_argument('--java',action='store_true',help='Start Java and AI too. Requires an existing dedicated MySQL database.')
ARGS.add_argument('--private-db',action='store_true',help='Start dedicated portable Windows MySQL, Java and AI')
ARGS.add_argument('--ai-tests',action='store_true')
ARGS.add_argument('--database')
ARGS.add_argument('--config',type=Path)
ARGS.add_argument('--home',type=Path)
a=ARGS.parse_args()
if a.private_db:a.java=True
os.chdir(ROOT)
LOCAL.mkdir(exist_ok=True)
env={**os.environ,'PYTHONUTF8':'1'}
ai_env={**env,'PYTHONPATH':os.pathsep.join(map(str,[LOCAL/'ai-packages',ROOT/'ai-service']))}
def run(*cmd,cwd=ROOT,environment=env):
    subprocess.run(cmd,cwd=cwd,env=environment,check=True)
def init():
    ENV.parent.mkdir(parents=True,exist_ok=True)
    if not ENV.exists():
        values=[]
        for line in (ROOT/'deploy/.env.example').read_text('utf8').splitlines():
            if line.endswith('='):line+=secrets.token_hex(24)
            values.append(line)
        with ENV.open('x',encoding='utf8') as f:f.write('\n'.join(values)+'\n')
        ENV.chmod(0o600)
    cfg=dict(s.split('=',1) for s in ENV.read_text('utf8').splitlines() if s and not s.startswith('#'))
    if len(cfg['RONG_METRICS_KEY'])<32:raise SystemExit('Invalid RONG_METRICS_KEY')
    (ENV.parent/'metrics.key').write_text(cfg['RONG_METRICS_KEY'],encoding='ascii')
    print('Private configuration:',ENV)
    return cfg
def compose(*args):
    init()
    binary=LOCAL/'tools/compose.exe'
    cli=[binary] if WIN and binary.exists() else ['docker','compose']
    run(*cli,'--env-file',ENV,'-f','deploy/compose.yaml',*args)
def build():
    run(NPM,'run','build',cwd=V3)
    if WIN:
        flags=['-Offline'] if a.offline else []
        run('powershell.exe','-NoProfile','-File','scripts/build-backend.ps1',*flags)
    else:
        flags=['-o'] if a.offline else []
        run('mvn',*flags,'-f','backend/pom.xml','-Dmaven.repo.local='+str(LOCAL/'m2'),'clean','package')
def check():
    for cmd in (NPM,'node','java','javac','mvn','docker'):
        print(cmd,shutil.which(cmd) or 'not on PATH')
    for file in [PY,V3/'dist/index.html',V3/'.runtime/qwen.gguf',LOCAL/'models',LOCAL/'ai-packages',ENV]:
        print(file,'OK' if file.exists() else 'missing')
    print('JAR',list((ROOT/'backend/rongedai-app/target').glob('rongedai-app-*.jar')))
def online(url):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=2) as r:
            return json.load(r).get('status')=='ok'
    except Exception:return False
urls={5188:'/api/v3/health',8080:'/api/v3/health',8001:'/health',8180:'/api/v3/health'}
def live(port):return online('http://127.0.0.1:'+str(port)+urls[port])
state=LOCAL/'run.json'
stop=LOCAL/'stop.request'
def state_active():
    if not state.exists():return False
    owner=json.loads(state.read_text('utf8'))['pid']
    if WIN:
        import ctypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.restype=ctypes.c_void_p
        handle=kernel.OpenProcess(0x1000,False,owner)
        if handle:
            kernel.CloseHandle(ctypes.c_void_p(handle))
            return True
        if ctypes.get_last_error()!=87:return True
    else:
        try:os.kill(owner,0);return True
        except ProcessLookupError:pass
    print('Previously launched supervisor no longer exists')
    state.unlink(missing_ok=True)
    return False

def supervisor():
    # Only this process has handles to the children. A stop file never kills a recycled PID.
    children=[]
    stack=ExitStack()
    signals=[]
    def interrupted(*args):signals.append(1)
    signal.signal(signal.SIGTERM,interrupted)
    signal.signal(signal.SIGINT,interrupted)
    with state.open('x') as f:json.dump({'pid':os.getpid(),'java':a.java},f)
    try:
        if stop.exists():stop.unlink()
        cfg=init()
        ports=[5188,8001,8080] if a.java else [5188]
        for port in ports:
            with socket.socket() as s:s.bind(('127.0.0.1',port))
        limited={k:v for k,v in env.items() if not k.startswith(('RONG_','MYSQL_'))}
        def start(cmd,location,e):
            children.append(subprocess.Popen(cmd,cwd=location,env=e,creationflags=HIDDEN))
        if a.java:
            if a.private_db:
                from local_db import local_db
                env.update(stack.enter_context(local_db(ROOT,cfg)))
            for k in ['RONG_DB_URL','RONG_DB_USER','RONG_DB_PASSWORD']:
                if not env.get(k):raise SystemExit('Set '+k+' for a dedicated database')
            jar=next((ROOT/'backend/rongedai-app/target').glob('rongedai-app-*.jar'))
            java={**cfg,**env,'RONG_BIND':'127.0.0.1','RONG_PORT':'8080','RONG_AI_URL':'http://127.0.0.1:8001'}
            for k in ['MYSQL_ROOT_PASSWORD','RONG_GRAFANA_PASSWORD','RONG_REDIS_KEY','RONG_AMQP_KEY','RONG_QDRANT_KEY']:java.pop(k,None)
            start(['java','-jar',jar,'--spring.profiles.active=prod'],ROOT,java)
            child={**limited,'PYTHONPATH':ai_env['PYTHONPATH'],'RONG_AI_KEY':java['RONG_AI_KEY'],'RONG_API_URL':'http://127.0.0.1:8080/api/v3'}
            start([PY,'-m','uvicorn','main:app','--app-dir','ai-service','--port','8001','--no-access-log'],ROOT,child)
        start([PY,'-m','uvicorn','server.main:app','--port','5188','--no-access-log'],V3,limited)
        while not stop.exists() and not signals:
            if any(p.poll() is not None for p in children):raise RuntimeError('Child stopped unexpectedly')
            time.sleep(.5)
    finally:
        for p in reversed(children):
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=8)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        stack.close()
        stop.unlink(missing_ok=True)
        state.unlink(missing_ok=True)
def launch():
    if state_active():raise SystemExit('Check status before starting again')
    if not PY.exists() or not (V3/'dist/index.html').exists():raise SystemExit('Run install and build first')
    with (LOCAL/'runtime.log').open('ab') as f:
        proc=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'serve']+(['--private-db'] if a.private_db else ['--java'] if a.java else []),
          stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,creationflags=HIDDEN,start_new_session=not WIN)
    for _ in range(140):
        if proc.poll() is not None:raise SystemExit('Startup failed. See .local/runtime.log')
        if state.exists() and live(5188) and (not a.java or live(8080) and live(8001)):
            print('http://127.0.0.1:5188/');return
        time.sleep(.5)
    raise SystemExit('Startup still pending. See .local/runtime.log')
def tests():
    run(PY,'-m','pytest','-q','tests/test_contracts.py')
    run(PY,'-m','pytest','-q',cwd=V3)
    for name in ['routes','flow']:run(PY,'tests/'+name+'.py',cwd=V3)
    run('node','--experimental-strip-types','tests/history.cjs',cwd=V3)
    run(PY,'tests/flow.py',cwd=V3,environment={**env,'RONG_AGENT_TEST':'1'})
    for name in ['db_smoke','identity_smoke','business_smoke','recovery_smoke']:
        run(sys.executable,'-X','utf8','tests/'+name+'.py')
    if a.ai_tests:
        for name in ['ai_health','documents_smoke','retrieval_smoke','graph_smoke','planner_catalog_smoke','planner_smoke','planner_inference','planner_live','portfolio_smoke','supervisor_smoke','agent_periods','evidence_smoke','model_load']:
            run(PY,'tests/'+name+'.py',environment=ai_env)
        run(sys.executable,'-X','utf8','tests/integrated_ai.py',environment={**env,'RONG_WEB_TEST':'1','RONG_ALLOWED_ORIGINS':'http://127.0.0.1:5198'})
if a.command=='init':init()
elif a.command=='check':check()
elif a.command=='install':
    if a.offline:raise SystemExit('Use prepared dependencies with build --offline')
    run(sys.executable,'-m','venv',V3/'.venv')
    run(PY,'-m','pip','install','-r','v3/requirements.txt')
    run(PY,'-m','pip','install','--target',LOCAL/'ai-packages','-r','ai-service/requirements.lock')
    run(NPM,'ci',cwd=V3)
elif a.command=='build':build()
elif a.command=='test':tests()
elif a.command=='start':launch()
elif a.command=='serve':supervisor()
elif a.command=='stop':
    if state_active():
        stop.touch()
        for _ in range(90):
            if not state.exists():break
            time.sleep(.25)
        if state_active():raise SystemExit('No acknowledgement. Check .local/run.json and runtime.log')
    print('Stopped')
elif a.command=='status':
    for n in urls:print(n,'ready' if live(n) else 'unavailable')
elif a.command=='compose':
    cmd=a.args[0] if a.args else 'check'
    compose(*{'check':['config','--quiet'],'start':['up','-d','--build'],'stop':['stop'],'status':['ps']}[cmd])
elif a.command=='knowledge':
    if not a.args:raise SystemExit('Provide a manifest or demo')
    run(PY,'ai-service/documents.py',*(['--demo'] if a.args[0]=='demo' else ['--manifest',a.args[0]]),environment=ai_env)
else:
    if not all([a.home,a.database,a.config,len(a.args)==1]):raise SystemExit('Specify file, --home, --config and --database')
    run(sys.executable,'-X','utf8','database/transfer.py',a.command,a.database,a.args[0],'--config',a.config,'--home',a.home)
