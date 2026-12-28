@echo off
setlocal
pushd "%~dp0backend"
if exist ".venv\Scripts\python.exe" (
  start "" /B ".venv\Scripts\python.exe" app.py > server-output.log 2>&1
) else (
  start "" /B py app.py > server-output.log 2>&1
)
echo Server started, waiting 5 seconds...
timeout /t 5 /nobreak >nul
curl -s http://localhost:10000/health
echo.
echo Done.
popd
