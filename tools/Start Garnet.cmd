@echo off
setlocal
cd /d "%~dp0.."
python -B tools\live.py --open
if errorlevel 1 pause
