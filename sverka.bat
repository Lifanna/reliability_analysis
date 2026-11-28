@echo off
chcp 65001 > nul
rem Сверка контрольных чисел: диссертация - программа (около 30 с; с мероприятиями: sverka.bat --vse)
cd /d "%~dp0"
".venv\Scripts\python.exe" backend\scripts\sverka.py %*
pause
