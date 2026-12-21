@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi, sqlalchemy, pymysql, uvicorn, yaml, openpyxl" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -X utf8 -m app demo
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. Check the message above and README.md.
pause
exit /b 1
