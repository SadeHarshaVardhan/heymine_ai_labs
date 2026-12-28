@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" (
  start "" /B ".venv\Scripts\python.exe" application.py > server-output.log 2>&1
) else (
  start "" /B py application.py > server-output.log 2>&1
)
echo HeyMine is starting, waiting 5 seconds...
timeout /t 5 /nobreak >nul
curl -s http://localhost:10000/health
echo.
echo Open http://localhost:10000 to use the whole app.
popd
