@echo off
chcp 65001 > nul
rem Однократная настройка базы данных PostgreSQL (спросит пароль пользователя postgres)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0backend\scripts\nastroika_bd.ps1"
pause
