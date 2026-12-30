@echo off
setlocal
cd /d "%~dp0"
set "runtime=python"
if exist ".venv\Scripts\python.exe" set "runtime=.venv\Scripts\python.exe"
"%runtime%" scripts\preview_v3.py
if errorlevel 1 pause
