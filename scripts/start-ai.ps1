$ErrorActionPreference = "Stop"
$root=Split-Path $PSScriptRoot -Parent
if (!$env:RONG_AI_KEY -or $env:RONG_AI_KEY.Length -lt 32) {throw 'Configure RONG_AI_KEY (at least 32 random characters)'}
$env:PYTHONPATH="$root\.local\ai-packages;$root\ai-service"
$env:PYTHONUTF8="1"
& "$root\v3\.venv\Scripts\python.exe" -m uvicorn main:app --app-dir "$root\ai-service" --host 127.0.0.1 --port 8001 --no-access-log
