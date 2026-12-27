"""Smoke test the packaged service on loopback, without touching an installed server."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
JAR = next((ROOT / "backend/rongedai-app/target").glob("rongedai-app-*.jar"))
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(profile, exercise=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = "http://127.0.0.1:" + str(port)
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(["java", "-jar", str(JAR), "--server.address=127.0.0.1",
                                 f"--server.port={port}", "--spring.profiles.active=" + profile],
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("JAR did not start")
                time.sleep(.25)
                try:
                    req = urllib.request.Request(base + "/api/v3/health?test=NO_LOG_QUERY",
                        headers={"X-Request-ID": "smoke-123", "X-Log-Test": "NO_LOG_TOKEN"})
                    with http.open(req, timeout=3) as response:
                        assert response.headers["X-Request-ID"] == "smoke-123"
                        assert json.load(response)["status"] == "ok"
                    break
                except urllib.error.URLError:
                    pass
            else:
                raise TimeoutError("Cannot reach Java service")
            for path in ("/v3/api-docs", "/swagger-ui/index.html"):
                try:
                    with http.open(base + path, timeout=10) as response:
                        assert profile == "dev" and response.status == 200
                        if path.endswith("api-docs"):
                            assert "/api/v3/health" in json.load(response)["paths"]
                except urllib.error.HTTPError as ex:
                    assert profile == "prod" and ex.code in (401, 403, 404)
            if exercise:
                exercise(base)
            time.sleep(.3)
        finally:
            proc.terminate()
            proc.wait(timeout=15)
            log.seek(0)
            events = log.read().decode("utf-8", "replace")
            if "smoke-123" not in events:
                print(events[-3000:])
        assert "NO_LOG_" not in events
        assert any(json.loads(line).get("requestId") == "smoke-123"
                   for line in events.splitlines() if line.startswith("{"))
        print(profile, "health, docs policy, structured logs OK")


if __name__ == "__main__":
    check("dev")
    if os.getenv("RONG_DB_URL"):
        check("prod")
    else:
        print("For prod with isolated MySQL, run tests/db_smoke.py")
