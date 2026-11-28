@echo off
chcp 65001 > nul
rem Автотесты расчётного ядра (контрольные числа раздела 8). Долгие тесты: proverka.bat -m slow
cd /d "%~dp0backend"
"..\.venv\Scripts\python.exe" -m pytest %*
pause
