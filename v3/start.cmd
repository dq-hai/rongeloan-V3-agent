@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo See README.md for environment setup.
 pause
 exit /b 1
)
if not exist "dist\index.html" (
 call npm run build
 if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m uvicorn server.main:app --host 127.0.0.1 --port 5188
pause
