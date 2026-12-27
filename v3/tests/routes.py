"""Two loopback servers, fresh stores and an independent browser origin."""
import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
def run():
    with tempfile.TemporaryDirectory() as root:
        services=[]
        try:
            for port in [5198,5199]:
                cmd=[sys.executable,'-m','uvicorn','tests.routes:app' if port==5199 else 'server.main:app','--host','127.0.0.1','--port',str(port),'--log-level','warning']
                p=subprocess.Popen(cmd,env={**os.environ,'DATA_DIR':str(Path(root)/str(port))})
                services.append(p)
                for _ in range(90):
                    if p.poll() is not None:raise RuntimeError('test port unavailable')
                    time.sleep(.15)
                    try:
                        urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v3/health',timeout=1).close()
                        break
                    except OSError:pass
                else:raise TimeoutError()
            subprocess.run(['node','tests/routes.cjs'],check=True)
        finally:
            for p in services:
                p.terminate();p.wait(timeout=10)
if __name__=='__main__':run()
else:
    from server.main import app as upstream
    from server.operations import router as identity
    from tests.fixture_v1 import router as fixture
    ui=upstream.routes.pop()
    upstream.include_router(fixture)
    upstream.routes.append(ui)
    from fastapi.middleware.cors import CORSMiddleware
    cors=CORSMiddleware(upstream,allow_origins=['http://127.0.0.1:5198'],allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
    async def app(scope,receive,send):
        if scope['type']=='http' and scope['path'].startswith('/api/v1/'):
            base='/api/v3/identity/' if scope['path'].startswith(('/api/v1/admin/','/api/v1/auth/')) else '/local/v1/'
            scope={**scope,'path':scope['path'].replace('/api/v1/',base),'headers':scope['headers']+[(b'x-lab',b'1')]}
        await cors(scope,receive,send)
