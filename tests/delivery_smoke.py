"""Launch isolated Windows test processes. AMQP starts late to exercise the SQL outbox."""
import json,os,secrets,socket,subprocess,tempfile,time
from pathlib import Path
from urllib.request import Request
from backend_smoke import ROOT,check,http
from db_smoke import instance,migrate
from contextlib import contextmanager

tools=ROOT/'.local/tools'
def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]

def wait(test,seconds=25):
    for _ in range(seconds*4):
        if test():return
        time.sleep(.25)
    raise TimeoutError('local service not ready')

def alive(port):
    try:
        with socket.create_connection(('127.0.0.1',port),.5):return True
    except OSError:return False

@contextmanager
def broker(folder):
    otp=next(p for p in (tools/'otp').rglob('bin/erl.exe') if not p.parent.parent.name.startswith('erts-')).parent.parent
    start=next((tools/'rabbit').rglob('rabbitmq-server.bat'))
    epmd=port()
    cookie=secrets.token_hex(16)
    # Isolate Erlang distribution, listener, node name, user directory and cookie from other services.
    env=dict(os.environ,ERLANG_HOME=str(otp),RABBITMQ_BASE=folder,RABBITMQ_NODE_IP_ADDRESS='127.0.0.1',
        RABBITMQ_NODENAME='rd'+str(amqp)+'@localhost',RABBITMQ_NODE_PORT=str(amqp),
        RABBITMQ_DIST_PORT=str(port()),ERL_EPMD_PORT=str(epmd),ERL_EPMD_ADDRESS='127.0.0.1',
        ERL_FLAGS='+S 2:2 -setcookie '+cookie+' -kernel inet_dist_use_interface {127,0,0,1}',
        RABBITMQ_DEFAULT_USER='test',RABBITMQ_DEFAULT_PASS=pw)
    with (ROOT/'.local/broker-test.log').open('wb') as out:
        daemon=subprocess.Popen([next(otp.rglob('epmd.exe')),'-address','127.0.0.1','-port',str(epmd)],env=env,cwd=folder,stdout=out,stderr=subprocess.STDOUT)
        wait(lambda:alive(epmd),4)
        proc=subprocess.Popen([start],env=env,cwd=folder,stdout=out,stderr=subprocess.STDOUT)
        try:
            wait(lambda:alive(amqp) or proc.poll() is not None,60)
            if proc.poll() is not None:raise RuntimeError('check .local/broker-test.log')
            yield
        finally:
            if proc.poll() is None:
                subprocess.run([start.with_name('rabbitmqctl.bat'),'shutdown'],env=env,cwd=folder,
                    stdout=out,stderr=subprocess.STDOUT,timeout=45)
                proc.wait(timeout=20)
            daemon.terminate();daemon.wait(timeout=8)

def test(base):
    def api(path,body=None,token='',method=None):
        headers={'Authorization':'Bearer '+token} if token else {}
        if body is not None:headers['Content-Type']='application/json'
        req=Request(base+'/api/v3/'+path,None if body is None else json.dumps(body).encode(),headers,method=method)
        with http.open(req,timeout=12) as r:return json.load(r)
    def login(user):
        return api('identity/admin/login',dict(username=user,password=pw))['token']
    admin=login('900001')
    user=api('identity/auth/register',dict(name='产品测试',password=pw))['username']
    uid=api('staff',token=admin)[0]['id']
    api('staff/'+str(uid),dict(departmentId=1,role='PRODUCT',status='ACTIVE'),admin,'PUT')
    product=login(user)
    data=dict(name='集成样本',minAge=18,maxAge=80,minAmount=1000,maxAmount=300000,rate=4,fee=0,
              minTerm=1,maxTerm=36,active=True,methods=['等额本金'])
    pid=api('products',data,product)['id']
    def read():return api('products',token=product)[0]['product']['rate']
    def cache():
        with socket.create_connection(('127.0.0.1',redis_port),2) as r:
            r.sendall(('AUTH '+pw+'\r\n').encode())
            assert r.recv(128).startswith(b'+OK')
            r.sendall(b'DBSIZE\r\n')
            return int(r.recv(128)[1:])
    assert read()==read()==4 and cache()==1
    api('products/'+str(pid),dict(data,rate=5,version=1),product,'PUT')
    assert read()==5 and cache()==2
    redis.terminate()
    redis.wait(timeout=10)
    assert read()==5
    print('Redis: SQL revision changed, old key ignored, server down read OK',flush=True)
    def query(q):return sql('USE '+name+';'+q)
    wait(lambda:int(query('SELECT MAX(attempts) FROM delivery_outbox'))>=1)
    if os.getenv('REDIS_ONLY'):return
    with broker(folder):
        wait(lambda:query('SELECT COUNT(*) FROM delivery_inbox')=='2',65)
        assert query('SELECT SUM(total) FROM operation_count')=='2'
        query('UPDATE delivery_outbox SET sent_at=NULL')
        wait(lambda:query('SELECT COUNT(*) FROM delivery_outbox WHERE sent_at IS NOT NULL')=='2')
        # A further transaction proves the queue drained beyond the repeated events.
        api('products/'+str(pid),dict(data,rate=6,version=2),product,'PUT')
        wait(lambda:query('SELECT COUNT(*) FROM delivery_inbox')=='3')
        assert query('SELECT SUM(total) FROM operation_count')=='3'
        print('RabbitMQ broker outage, retry, 2 re-deliveries and 3 unique effects OK',flush=True)

if __name__=='__main__':
    with instance() as (mysql,sql,_,_),tempfile.TemporaryDirectory(dir=tools) as folder:
        name=migrate(mysql,sql,False)
        redis_port,amqp=port(),port()
        pw=secrets.token_hex(20)
        os.environ.update(RONG_BOOTSTRAP_USER='900001',RONG_BOOTSTRAP_PASSWORD=pw,
            RONG_REDIS_URL=f'redis://:{pw}@127.0.0.1:{redis_port}',
            RONG_AMQP_URL=f'amqp://test:{pw}@127.0.0.1:{amqp}')
        exe=next((tools/'redis').rglob('redis-server.exe'))
        config=Path(folder)/'redis.conf'
        config.write_text(f'bind 127.0.0.1\nport {redis_port}\nsave ""\nrequirepass {pw}\n',encoding='ascii')
        with (ROOT/'.local/redis-test.log').open('wb') as log:
            redis=subprocess.Popen([exe,'redis.conf'],cwd=folder,stdout=log,stderr=subprocess.STDOUT)
            try:
                wait(lambda:alive(redis_port),10)
                check('prod',test)
            finally:
                if redis.poll() is None:
                    redis.terminate()
                    redis.wait(timeout=10)
