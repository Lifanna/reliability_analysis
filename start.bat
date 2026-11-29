@echo off
chcp 65001 > nul
rem Запуск программы: сервер на http://localhost:8000 (окно не закрывать во время работы)
cd /d "%~dp0"
if not exist ".env" (
  echo Сначала запустите nastroika_bd.bat
  pause
  exit /b 1
)
start "" cmd /c "timeout /t 5 /nobreak > nul & start http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn app.api.main:app --app-dir backend --host 127.0.0.1 --port 8000
pause
