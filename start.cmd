@echo off
cd /d "%~dp0"
python studio.py --gui
if errorlevel 1 pause
