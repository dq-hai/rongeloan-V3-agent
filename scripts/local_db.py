"""Managed loopback database. Uses only .local/work-db, never an installed service."""
from pathlib import Path
import os,re,subprocess,socket,time
from contextlib import contextmanager

@contextmanager
def local_db(root,cfg):
    local=root/'.local'
    home=Path(os.getenv('MYSQL_TEST_HOME',local/'mysql-8.4.11-winx64')).resolve()
    data=local/'work-db'
    binary=home/'bin/mysqld.exe'
    if not binary.exists():raise FileNotFoundError(binary)
    args=['mysqld.exe','--no-defaults','--basedir=.','--datadir='+os.path.relpath(data,home),'--mysqlx=OFF']
    if not data.exists():
        subprocess.run(args+['--initialize-insecure','--console'],cwd=home,executable=binary,check=True)
    admin=cfg['MYSQL_ROOT_PASSWORD']
    pw=cfg['RONG_DB_PASSWORD']
    if not all(re.fullmatch('[0-9a-fA-F]{40,72}',x) for x in [admin,pw]):
        raise ValueError('For the private lab use generated hex database passwords.')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    auth=local/'deploy'/'work-client.cnf'
    init=local/'deploy'/'work-init.sql'
    auth.write_text(f'[client]\nhost=127.0.0.1\nport={port}\nuser=root\npassword={admin}\nprotocol=TCP\n',encoding='ascii')
    init.write_text(f"""ALTER USER 'root'@'localhost' IDENTIFIED BY '{admin}';
CREATE DATABASE IF NOT EXISTS rong_local CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'rong_local'@'localhost' IDENTIFIED BY '{pw}';
GRANT ALL ON rong_local.* TO 'rong_local'@'localhost';
""",encoding='ascii')
    auth.chmod(0o600)
    init.chmod(0o600)
    def client(tool,*params):
        return subprocess.run([home/('bin/'+tool+'.exe'),'--defaults-file='+os.path.relpath(auth,root),*params],
                              capture_output=True,timeout=20).returncode
    proc=subprocess.Popen(args+['--console','--bind-address=127.0.0.1',f'--port={port}',
        '--init-file='+os.path.relpath(init,data)],cwd=home,executable=binary)
    try:
        for _ in range(90):
            if proc.poll() is not None:raise RuntimeError('Dedicated MySQL exited')
            if client('mysql','-e','SELECT 1')==0:break
            time.sleep(.25)
        else:raise TimeoutError('Dedicated MySQL not ready')
        init.unlink()
        yield {'RONG_DB_URL':f'jdbc:mysql://127.0.0.1:{port}/rong_local?sslMode=REQUIRED&connectionTimeZone=UTC',
               'RONG_DB_USER':'rong_local','RONG_DB_PASSWORD':pw}
    finally:
        if proc.poll() is None:
            client('mysqladmin','shutdown')
            try:proc.wait(timeout=25)
            except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        auth.unlink(missing_ok=True)
        init.unlink(missing_ok=True)
