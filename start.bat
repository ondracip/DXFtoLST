@echo off
rem Spusti backend (port 8000) i frontend (port 5173) a otevre prohlizec.
rem Zavreni aplikace: zavrete obe minimalizovana okna "DXF2LST backend" a "DXF2LST frontend".
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
  echo Chybi backend\.venv - nejdriv proved instalaci podle navodu.
  pause
  exit /b 1
)

start "DXF2LST backend" /min cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "DXF2LST frontend" /min cmd /k "cd /d %~dp0frontend && npm run dev"

rem pockat, nez oba servery nabehnou
timeout /t 5 /nobreak >nul
start "" http://localhost:5173
