"""Launch an isolated application for the mutating browser test."""
import os, subprocess, sys, tempfile, time, urllib.request
with tempfile.TemporaryDirectory() as root:
    url='http://127.0.0.1:5198'
    p=subprocess.Popen([sys.executable,'-m','uvicorn','server.main:app','--host','127.0.0.1','--port','5198','--log-level','warning'],env={**os.environ,'DATA_DIR':root},cwd=os.getcwd())
    try:
        for _ in range(50):
            if p.poll() is not None:raise RuntimeError('isolated port unavailable')
            time.sleep(.15)
            try:
                urllib.request.urlopen(url+'/api/v3/health',timeout=1).close()
                if p.poll() is None:break
            except OSError:pass
        else:raise TimeoutError()
        subprocess.run(['node','tests/online.cjs' if os.getenv('RONG_WEB_TEST') else 'tests/agent.cjs' if os.getenv('RONG_AGENT_TEST') else 'tests/flow.cjs'],check=True,env={**os.environ,'FLOW_URL':url})
    finally:
        p.terminate();p.wait(timeout=10)

