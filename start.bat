@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run install.bat first. & exit /b 1)
".venv\Scripts\python.exe" FGO-py\fgoHeadless.py %*
exit /b %errorlevel%
