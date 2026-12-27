import json
import os
import secrets
import socket
import subprocess
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

http=build_opener(ProxyHandler({}))
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
key=secrets.token_hex(32)
url=f"http://127.0.0.1:{port}"
proc=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--app-dir","ai-service","--host",
                      "127.0.0.1","--port",str(port),"--no-access-log"],env={**os.environ,"RONG_AI_KEY":key})
try:
    for _ in range(180):
        if proc.poll() is not None:raise RuntimeError("startup failed")
        try:
            state=json.load(http.open(url+"/health",timeout=2))
            assert state["status"]=="ok"
            break
        except OSError:time.sleep(.3)
    else:raise TimeoutError("server startup")
    try:http.open(Request(url+"/internal/check",b""),timeout=5)
    except HTTPError as e:assert e.code==403
    else:raise AssertionError("unguarded interface")
    r=json.load(http.open(Request(url+"/internal/check",b"",headers={"X-Service-Key":key}),timeout=20))
    assert r["dimensions"]==512
    print(r,flush=True)
finally:
    proc.terminate()
    proc.wait(timeout=12)
