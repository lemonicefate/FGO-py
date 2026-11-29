@echo off
setlocal
cd /d "%~dp0"
echo Stop FGO-py first. Syncs dependencies of this downloaded revision only.
call install.bat %*
exit /b %errorlevel%
