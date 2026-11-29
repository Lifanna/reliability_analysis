@echo off
chcp 65001 > nul
rem Автотесты: расчётное ядро и API (контрольные числа раздела 8), затем интерфейс. Долгие тесты: proverka.bat -m slow
cd /d "%~dp0backend"
"..\.venv\Scripts\python.exe" -m pytest %*
cd /d "%~dp0frontend"
if exist "node_modules" call npm test
pause
