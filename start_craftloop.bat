@echo off
title Craftloop AI ? Autonomous OS Launcher
cd /d "%~dp0backend"
call venv\Scripts\activate.bat
start "" http://127.0.0.1:8000/dashboard
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
